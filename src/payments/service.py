"""Payment business logic: Stripe Checkout, webhook processing, refunds."""

import logging

import stripe

from src.core.config import settings
from src.core.exceptions import BadRequestException, ConflictException, ForbiddenException, NotFoundException
from src.inventory.service import InventoryService
from src.orders.models import OrderStatus
from src.orders.repository import OrderRepository
from src.payments.models import PaymentStatus
from src.payments.repository import PaymentRepository, ProcessedEventRepository
from src.payments.schemas import CheckoutResponse, PaymentResponse, RefundResponse
from src.payments.webhook_handlers import route_event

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

        # H2/H4: Atomic payment — insert pending row first, then call Stripe.
        # IntegrityError on order_id unique constraint prevents double-payment race.
        from sqlalchemy.exc import IntegrityError
        try:
            payment = await self.payment_repo.create(
                order_id=order_id,
                stripe_session_id="pending",  # placeholder until Stripe responds
                amount=order.total_amount,
                currency="usd",
            )
        except IntegrityError:
            raise ConflictException(detail="A payment already exists for this order")

        # Build line_items from order items
        line_items = []
        for item in order.items:
            product_name = item.product.name if item.product else f"Product {item.product_id}"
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
            # Stripe failed — mark the pre-inserted payment as failed
            logger.error("Stripe checkout creation failed for order %s: %s", order_id, exc)
            await self.payment_repo.update_status(payment, PaymentStatus.FAILED)
            raise BadRequestException(detail=f"Payment processing error: {exc.user_message or 'please try again'}")

        # Update payment with real Stripe session ID
        payment.stripe_session_id = session.id
        await self.payment_repo.session.flush()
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

        # Atomic dedup: insert first, process only if we won the race
        if not await self.event_repo.try_insert(event_id, event_type):
            logger.info("Duplicate webhook event %s — skipping", event_id)
            return

        try:
            await route_event(
                event_type,
                event["data"]["object"],
                self.payment_repo,
                self.order_repo,
                self.inventory_service,
            )
        except Exception as exc:
            logger.error("Error processing webhook event %s (%s): %s", event_id, event_type, exc)
            raise

        logger.info("Webhook event %s (%s) processed", event_id, event_type)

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
            raise BadRequestException(detail=f"Refund processing error: {exc.user_message or 'please try again'}")

        await self.payment_repo.update_status(payment, PaymentStatus.REFUNDED)
        logger.info("Payment %s refunded (refund id: %s)", payment.id, refund_obj.id)

        return RefundResponse(
            payment_id=payment.id,
            status=PaymentStatus.REFUNDED,
            refund_id=refund_obj.id,
        )
