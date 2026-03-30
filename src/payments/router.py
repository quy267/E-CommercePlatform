"""Payments API endpoints: checkout, webhook, status, refund."""

from fastapi import APIRouter, Depends, Request

from src.auth.dependencies import get_current_active_user, require_admin
from src.auth.models import User, UserRole
from src.core.config import settings
from src.payments.dependencies import get_payment_service
from src.payments.schemas import CheckoutRequest, CheckoutResponse, PaymentResponse, RefundResponse
from src.payments.service import PaymentService
from src.payments.webhook_handler import verify_and_parse_webhook

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    req: CheckoutRequest,
    current_user: User = Depends(get_current_active_user),
    service: PaymentService = Depends(get_payment_service),
) -> CheckoutResponse:
    """Create a Stripe Checkout session for the given order."""
    return await service.create_checkout(req.order_id, current_user.id)


@router.post("/webhook", status_code=200)
async def stripe_webhook(
    request: Request,
    service: PaymentService = Depends(get_payment_service),
) -> dict:
    """Receive and process Stripe webhook events.

    Reads raw body to preserve bytes for signature verification.
    No JWT auth — secured by Stripe signature only.
    """
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")
    event = verify_and_parse_webhook(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)
    await service.process_webhook_event(event)
    return {"status": "ok"}


@router.get("/{order_id}", response_model=PaymentResponse)
async def get_payment(
    order_id: int,
    current_user: User = Depends(get_current_active_user),
    service: PaymentService = Depends(get_payment_service),
) -> PaymentResponse:
    """Get payment status for an order. Owner or admin only."""
    is_admin = current_user.role == UserRole.ADMIN
    return await service.get_payment_status(order_id, current_user.id, is_admin=is_admin)


@router.post("/{order_id}/refund", response_model=RefundResponse)
async def refund_payment(
    order_id: int,
    _admin: User = Depends(require_admin),
    service: PaymentService = Depends(get_payment_service),
) -> RefundResponse:
    """Issue a full refund for a completed payment (admin only)."""
    return await service.refund(order_id)
