"""Payment and ProcessedEvent data access layer."""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.payments.models import Payment, PaymentStatus, ProcessedEvent


class PaymentRepository:
    """Async repository for Payment CRUD operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        order_id: int,
        stripe_session_id: str,
        amount: Decimal,
        currency: str = "usd",
    ) -> Payment:
        """Create a new pending payment record."""
        payment = Payment(
            order_id=order_id,
            stripe_session_id=stripe_session_id,
            amount=amount,
            currency=currency,
            status=PaymentStatus.PENDING,
        )
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def get_by_order_id(self, order_id: int) -> Payment | None:
        """Fetch payment by order ID."""
        stmt = select(Payment).where(Payment.order_id == order_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_session_id(self, stripe_session_id: str) -> Payment | None:
        """Fetch payment by Stripe session ID."""
        stmt = select(Payment).where(Payment.stripe_session_id == stripe_session_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def update_status(
        self,
        payment: Payment,
        new_status: PaymentStatus,
        payment_intent_id: str | None = None,
    ) -> Payment:
        """Update payment status and optionally set payment_intent_id, then flush."""
        payment.status = new_status
        if payment_intent_id is not None:
            payment.stripe_payment_intent_id = payment_intent_id
        await self.session.flush()
        return payment


class ProcessedEventRepository:
    """Async repository for webhook event deduplication."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def exists(self, stripe_event_id: str) -> bool:
        """Return True if the event has already been processed."""
        stmt = select(ProcessedEvent.id).where(
            ProcessedEvent.stripe_event_id == stripe_event_id
        )
        result = await self.session.execute(stmt)
        return result.scalars().first() is not None

    async def create(self, stripe_event_id: str, event_type: str) -> ProcessedEvent:
        """Record a processed event to prevent reprocessing."""
        event = ProcessedEvent(
            stripe_event_id=stripe_event_id,
            event_type=event_type,
        )
        self.session.add(event)
        await self.session.flush()
        return event
