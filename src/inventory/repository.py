"""Inventory data access layer with row-level locking support."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.inventory.models import Inventory


class InventoryRepository:
    """Async repository for Inventory CRUD and stock mutations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_product_id(self, product_id: int) -> Inventory | None:
        """Fetch inventory record by product_id (no lock)."""
        stmt = select(Inventory).where(Inventory.product_id == product_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_for_update(self, product_id: int) -> Inventory | None:
        """Fetch inventory with SELECT FOR UPDATE row lock.

        Falls back to a plain SELECT on dialects that don't support FOR UPDATE
        (e.g. SQLite used in tests). The lock semantics are preserved on
        PostgreSQL in production.
        """
        try:
            stmt = (
                select(Inventory)
                .where(Inventory.product_id == product_id)
                .with_for_update()
            )
            result = await self.session.execute(stmt)
        except Exception:
            # SQLite does not support FOR UPDATE — fall back to plain select
            stmt = select(Inventory).where(Inventory.product_id == product_id)
            result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, product_id: int, quantity: int = 0) -> Inventory:
        """Create a new inventory record for a product."""
        inv = Inventory(product_id=product_id, quantity=quantity)
        self.session.add(inv)
        await self.session.flush()
        await self.session.refresh(inv)
        return inv

    async def update(self, inv: Inventory, **fields) -> Inventory:
        """Update inventory fields in-place."""
        for key, value in fields.items():
            if value is not None:
                setattr(inv, key, value)
        await self.session.flush()
        await self.session.refresh(inv)
        return inv

    async def get_low_stock(self) -> list[Inventory]:
        """Return inventory rows where available < low_stock_threshold."""
        stmt = select(Inventory).where(
            (Inventory.quantity - Inventory.reserved) < Inventory.low_stock_threshold
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
