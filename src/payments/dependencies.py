"""FastAPI dependency providers for the payments domain."""

import stripe
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.infra.database import get_session
from src.inventory.dependencies import get_inventory_service
from src.inventory.service import InventoryService
from src.orders.repository import OrderRepository
from src.payments.repository import PaymentRepository, ProcessedEventRepository
from src.payments.service import PaymentService


def get_payment_service(
    session: AsyncSession = Depends(get_session),
    inventory_service: InventoryService = Depends(get_inventory_service),
) -> PaymentService:
    """Dependency for PaymentService. All repos share the same session/transaction."""
    stripe.api_key = settings.STRIPE_SECRET_KEY
    return PaymentService(
        payment_repo=PaymentRepository(session),
        event_repo=ProcessedEventRepository(session),
        order_repo=OrderRepository(session),
        inventory_service=inventory_service,
    )
