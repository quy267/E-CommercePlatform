"""Payment business logic: Stripe Checkout, webhook processing, refunds."""

import logging

import stripe
from sqlalchemy import select

from src.core.config import settings
from src.core.exceptions import BadRequestException, ConflictException, ForbiddenException, NotFoundException
from src.inventory.service import InventoryService
from src.notifications.tasks import send_payment_confirmation
from src.orders.models import OrderStatus
from src.orders.repository import OrderRepository
from src.payments.models import Payment, PaymentStatus
from src.payments.repository import PaymentRepository, ProcessedEventRepository
from src.payments.schemas import CheckoutResponse, PaymentResponse, RefundResponse

logger = logging.getLogger(__name__)


class PaymentService:
    """Orchestrates Stripe Checkout sessions, webhook processing, and refunds."""

    def __init__(
        self,
        payment_repo: PaymentRepository,
        event_repo: ProcessedEventRepository,
        order_repo: OrderRepository,
        inventory_service: InventoryService | None = None,
    ) -> None:
        self.payment_repo = payment_repo
        self.event_repo = event_repo
        self.order_repo = order_repo
        self.inventory_service = inventory_service

    # ------------------------------------------------------------------
    # Checkout
    # ------------------------------------------------------------------

    async def create_checkout(self, order_id: int, user_id: int) -> CheckoutResponse:
        """Create a Stripe Checkout session for a pending order.

        Raises:
            NotFoundException: order not found
            BadRequestException: order not pending or belongs to another user
            ConflictException: payment already exists for this order
        """
        order = await self.order_repo.get_by_id(order_id)
        if order is None:
            raise NotFoundException(detail=f"Order {order_id} not found")
        if order.user_id != user_id:
            raise BadRequestException(detail="Order does not belong to the current user")
        if order.status != OrderStatus.PENDING:
            raise BadRequestException(
                detail=f"Order is not in pending status (current: {order.status})"
            )

        existing = await self.payment_repo.get_by_order_id(order_id)
        if existing is not None:
            raise ConflictException(detail="A payment already exists for this order")

        # Build line_items from order items
        line_items = []
        for item in order.items:
            product_name = item.product.name if item.product else f"Product {item.product_id}"
            # Stripe expects amounts in cents (integer)
            unit_amount = int(item.unit_price * 100)
            line_items.append(
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {"name": product_name},
                        "unit_amount": unit_amount,
                    },
                    "quantity": item.quantity,
                }
            )

        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            session = stripe.checkout.Session.create(
                payment_method_types=["card"],
                line_items=line_items,
                mode="payment",
                success_url=settings.STRIPE_SUCCESS_URL,
                cancel_url=settings.STRIPE_CANCEL_URL,
                metadata={"order_id": str(order_id)},
            )
        except stripe.error.StripeError as exc:
            logger.error("Stripe checkout creation failed for order %s: %s", order_id, exc)
            raise BadRequestException(detail=f"Stripe error: {exc.user_message or str(exc)}")

        payment = await self.payment_repo.create(
            order_id=order_id,
            stripe_session_id=session.id,
            amount=order.total_amount,
            currency="usd",
        )
        logger.info("Payment %s created for order %s (session %s)", payment.id, order_id, session.id)

        return CheckoutResponse(checkout_url=session.url, session_id=session.id)

    # ------------------------------------------------------------------
    # Webhook
    # ------------------------------------------------------------------

    async def process_webhook_event(self, event: stripe.Event) -> None:
        """Idempotently process a verified Stripe webhook event.

        Deduplicates via ProcessedEvent table. Routes by event.type.
        """
        event_id = event["id"]
        event_type = event["type"]

        if await self.event_repo.exists(event_id):
            logger.info("Duplicate webhook event %s — skipping", event_id)
            return

        try:
            await self._route_event(event_type, event["data"]["object"])
        except Exception as exc:
            logger.error("Error processing webhook event %s (%s): %s", event_id, event_type, exc)
            raise

        await self.event_repo.create(stripe_event_id=event_id, event_type=event_type)
        logger.info("Webhook event %s (%s) processed", event_id, event_type)

    async def _route_event(self, event_type: str, data_object: dict) -> None:
        """Dispatch event to the appropriate handler."""
        if event_type == "checkout.session.completed":
            await self._handle_checkout_completed(data_object)
        elif event_type == "checkout.session.expired":
            await self._handle_checkout_expired(data_object)
        elif event_type == "charge.refunded":
            await self._handle_charge_refunded(data_object)
        else:
            logger.debug("Unhandled Stripe event type: %s", event_type)

    async def _handle_checkout_completed(self, session_obj: dict) -> None:
        """Update payment to completed + order to paid on successful checkout."""
        session_id = session_obj.get("id")
        payment_intent_id = session_obj.get("payment_intent")

        payment = await self.payment_repo.get_by_session_id(session_id)
        if payment is None:
            logger.warning("checkout.session.completed: no payment for session %s", session_id)
            return

        # Verify Stripe charged amount matches local payment record
        stripe_amount_cents = session_obj.get("amount_total")
        if stripe_amount_cents is not None:
            expected_cents = int(payment.amount * 100)
            if stripe_amount_cents != expected_cents:
                logger.error(
                    "Amount mismatch for payment %s: Stripe=%s, local=%s cents",
                    payment.id, stripe_amount_cents, expected_cents,
                )
                await self.payment_repo.update_status(payment, PaymentStatus.FAILED)
                return

        await self.payment_repo.update_status(
            payment,
            PaymentStatus.COMPLETED,
            payment_intent_id=payment_intent_id,
        )

        order = await self.order_repo.get_by_id(payment.order_id)
        if order is not None and order.status == OrderStatus.PENDING:
            # Confirm inventory reservations
            if self.inventory_service and order.items:
                for item in order.items:
                    try:
                        await self.inventory_service.confirm_reservation(
                            item.product_id, item.quantity
                        )
                    except Exception:
                        logger.warning(
                            "Inventory confirmation skipped for product %s",
                            item.product_id,
                        )
            await self.order_repo.update_status(order, OrderStatus.PAID)
            logger.info("Order %s marked as paid via webhook", payment.order_id)

            # Dispatch payment confirmation email (user email from payment metadata)
            try:
                send_payment_confirmation.delay(
                    str(order.id),
                    session_obj.get("customer_email", ""),
                    session_obj.get("customer_details", {}).get("name", ""),
                    str(payment.amount),
                )
            except Exception:
                logger.warning(
                    "Failed to dispatch payment confirmation for order %s",
                    order.id,
                )

    async def _handle_checkout_expired(self, session_obj: dict) -> None:
        """Mark payment as failed when checkout session expires."""
        session_id = session_obj.get("id")
        payment = await self.payment_repo.get_by_session_id(session_id)
        if payment is None:
            logger.warning("checkout.session.expired: no payment for session %s", session_id)
            return
        await self.payment_repo.update_status(payment, PaymentStatus.FAILED)

    async def _handle_charge_refunded(self, charge_obj: dict) -> None:
        """Mark payment as refunded on charge.refunded event."""
        payment_intent_id = charge_obj.get("payment_intent")
        if not payment_intent_id:
            return
        stmt = select(Payment).where(Payment.stripe_payment_intent_id == payment_intent_id)
        result = await self.payment_repo.session.execute(stmt)
        payment = result.scalars().first()
        if payment is None:
            logger.warning("charge.refunded: no payment for intent %s", payment_intent_id)
            return
        await self.payment_repo.update_status(payment, PaymentStatus.REFUNDED)

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    async def get_payment_status(
        self, order_id: int, user_id: int, *, is_admin: bool = False
    ) -> PaymentResponse:
        """Return the payment record for an order. Owner or admin only.

        Raises:
            NotFoundException: no payment record for this order
            ForbiddenException: user does not own the order
        """
        payment = await self.payment_repo.get_by_order_id(order_id)
        if payment is None:
            raise NotFoundException(detail=f"No payment found for order {order_id}")
        if not is_admin:
            order = await self.order_repo.get_by_id(order_id)
            if order is None or order.user_id != user_id:
                raise ForbiddenException(detail="Access denied")
        return PaymentResponse.model_validate(payment)

    # ------------------------------------------------------------------
    # Refund
    # ------------------------------------------------------------------

    async def refund(self, order_id: int) -> RefundResponse:
        """Issue a full refund for a completed payment (admin only).

        Raises:
            NotFoundException: no payment for this order
            BadRequestException: payment not in completed status
        """
        payment = await self.payment_repo.get_by_order_id(order_id)
        if payment is None:
            raise NotFoundException(detail=f"No payment found for order {order_id}")
        if payment.status != PaymentStatus.COMPLETED:
            raise BadRequestException(
                detail=f"Cannot refund payment with status '{payment.status}'"
            )
        if not payment.stripe_payment_intent_id:
            raise BadRequestException(detail="Payment has no payment_intent_id; cannot refund")

        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            refund_obj = stripe.Refund.create(
                payment_intent=payment.stripe_payment_intent_id
            )
        except stripe.error.StripeError as exc:
            logger.error("Stripe refund failed for payment %s: %s", payment.id, exc)
            raise BadRequestException(detail=f"Stripe refund error: {exc.user_message or str(exc)}")

        await self.payment_repo.update_status(payment, PaymentStatus.REFUNDED)
        logger.info("Payment %s refunded (refund id: %s)", payment.id, refund_obj.id)

        return RefundResponse(
            payment_id=payment.id,
            status=PaymentStatus.REFUNDED,
            refund_id=refund_obj.id,
        )
