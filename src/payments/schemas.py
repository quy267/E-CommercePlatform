"""Pydantic schemas for payment request/response contracts."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from src.payments.models import PaymentStatus


class CheckoutRequest(BaseModel):
    """Request body for creating a Stripe Checkout session."""

    order_id: int


class CheckoutResponse(BaseModel):
    """Stripe Checkout session details returned to client."""

    checkout_url: str
    session_id: str


class PaymentResponse(BaseModel):
    """Payment record returned to client."""

    id: uuid.UUID
    order_id: int
    status: PaymentStatus
    amount: Decimal
    currency: str
    stripe_session_id: str
    stripe_payment_intent_id: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RefundResponse(BaseModel):
    """Refund result returned to admin."""

    payment_id: uuid.UUID
    status: str
    refund_id: str | None = None
