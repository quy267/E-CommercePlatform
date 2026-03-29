"""FastAPI dependencies for the inventory domain."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.infra.database import get_session
from src.inventory.repository import InventoryRepository
from src.inventory.service import InventoryService


def get_inventory_repo(session: AsyncSession = Depends(get_session)) -> InventoryRepository:
    """Dependency for InventoryRepository."""
    return InventoryRepository(session)


def get_inventory_service(
    repo: InventoryRepository = Depends(get_inventory_repo),
) -> InventoryService:
    """Dependency for InventoryService."""
    return InventoryService(repo)
