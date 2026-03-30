"""Webhook event handlers extracted from PaymentService for modularization."""

import logging

from sqlalchemy import select

from src.inventory.service import InventoryService
from src.notifications.tasks import send_payment_confirmation
from src.orders.models import OrderStatus
from src.orders.repository import OrderRepository
from src.payments.models import Payment, PaymentStatus
from src.payments.repository import PaymentRepository

logger = logging.getLogger(__name__)


async def route_event(
    event_type: str,
    data_object: dict,
    payment_repo: PaymentRepository,
    order_repo: OrderRepository,
    inventory_service: InventoryService | None,
) -> None:
    """Dispatch webhook event to the appropriate handler."""
    ctx = _Ctx(payment_repo, order_repo, inventory_service)
    if event_type == "checkout.session.completed":
        await _handle_checkout_completed(ctx, data_object)
    elif event_type == "checkout.session.expired":
        await _handle_checkout_expired(ctx, data_object)
    elif event_type == "charge.refunded":
        await _handle_charge_refunded(ctx, data_object)
    else:
        logger.debug("Unhandled Stripe event type: %s", event_type)


class _Ctx:
    """Minimal context for handler dependencies."""
    __slots__ = ("payment_repo", "order_repo", "inventory_service")

    def __init__(self, pr: PaymentRepository, or_: OrderRepository, inv: InventoryService | None):
        self.payment_repo = pr
        self.order_repo = or_
        self.inventory_service = inv


async def _handle_checkout_completed(ctx: _Ctx, session_obj: dict) -> None:
    """Update payment to completed + order to paid on successful checkout."""
    session_id = session_obj.get("id")
    payment_intent_id = session_obj.get("payment_intent")

    payment = await ctx.payment_repo.get_by_session_id(session_id)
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
            await ctx.payment_repo.update_status(payment, PaymentStatus.FAILED)
            return

    await ctx.payment_repo.update_status(
        payment, PaymentStatus.COMPLETED, payment_intent_id=payment_intent_id,
    )

    order = await ctx.order_repo.get_by_id(payment.order_id)
    if order is not None and order.status == OrderStatus.PENDING:
        if ctx.inventory_service and order.items:
            for item in order.items:
                try:
                    await ctx.inventory_service.confirm_reservation(item.product_id, item.quantity)
                except Exception:
                    logger.warning("Inventory confirmation skipped for product %s", item.product_id)
        await ctx.order_repo.update_status(order, OrderStatus.PAID)
        logger.info("Order %s marked as paid via webhook", payment.order_id)

        try:
            send_payment_confirmation.delay(
                str(order.id),
                session_obj.get("customer_email", ""),
                session_obj.get("customer_details", {}).get("name", ""),
                str(payment.amount),
            )
        except Exception:
            logger.warning("Failed to dispatch payment confirmation for order %s", order.id)


async def _handle_checkout_expired(ctx: _Ctx, session_obj: dict) -> None:
    """Mark payment as failed and cancel order when checkout session expires."""
    session_id = session_obj.get("id")
    payment = await ctx.payment_repo.get_by_session_id(session_id)
    if payment is None:
        logger.warning("checkout.session.expired: no payment for session %s", session_id)
        return
    await ctx.payment_repo.update_status(payment, PaymentStatus.FAILED)

    order = await ctx.order_repo.get_by_id(payment.order_id)
    if order is not None and order.status == OrderStatus.PENDING:
        if ctx.inventory_service and order.items:
            for item in order.items:
                try:
                    await ctx.inventory_service.release_reservation(item.product_id, item.quantity)
                except Exception:
                    logger.warning("Inventory release skipped for product %s on expired checkout", item.product_id)
        await ctx.order_repo.update_status(order, OrderStatus.CANCELLED)
        logger.info("Order %s cancelled due to expired checkout", payment.order_id)


async def _handle_charge_refunded(ctx: _Ctx, charge_obj: dict) -> None:
    """Mark payment as refunded on charge.refunded event."""
    payment_intent_id = charge_obj.get("payment_intent")
    if not payment_intent_id:
        return
    stmt = select(Payment).where(Payment.stripe_payment_intent_id == payment_intent_id)
    result = await ctx.payment_repo.session.execute(stmt)
    payment = result.scalars().first()
    if payment is None:
        logger.warning("charge.refunded: no payment for intent %s", payment_intent_id)
        return
    await ctx.payment_repo.update_status(payment, PaymentStatus.REFUNDED)
