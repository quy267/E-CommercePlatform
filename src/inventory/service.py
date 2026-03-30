"""Inventory business logic — stock reservation, confirmation, and release."""

from src.core.exceptions import BadRequestException, NotFoundException
from src.inventory.models import Inventory
from src.inventory.repository import InventoryRepository
from src.inventory.schemas import InventoryUpdate


class InventoryService:
    """Service for inventory management and stock mutations."""

    def __init__(self, repo: InventoryRepository) -> None:
        self.repo = repo

    async def get_stock(self, product_id: int) -> Inventory:
        """Return inventory record for product or raise NotFoundException."""
        inv = await self.repo.get_by_product_id(product_id)
        if inv is None:
            raise NotFoundException(detail=f"No inventory record for product {product_id}")
        return inv

    async def ensure_inventory(self, product_id: int) -> Inventory:
        """Return existing inventory or auto-create one with quantity=0."""
        inv = await self.repo.get_by_product_id(product_id)
        if inv is None:
            inv = await self.repo.create(product_id=product_id, quantity=0)
        return inv

    async def update_stock(self, product_id: int, data: InventoryUpdate) -> Inventory:
        """Admin: update quantity and/or low_stock_threshold."""
        inv = await self.repo.get_by_product_id(product_id)
        if inv is None:
            raise NotFoundException(detail=f"No inventory record for product {product_id}")
        updates = {}
        if data.quantity is not None:
            if data.quantity < inv.reserved:
                raise BadRequestException(
                    detail=f"Cannot set quantity {data.quantity} below reserved {inv.reserved}"
                )
            updates["quantity"] = data.quantity
        if data.low_stock_threshold is not None:
            updates["low_stock_threshold"] = data.low_stock_threshold
        if updates:
            inv = await self.repo.update(inv, **updates)
        return inv

    async def reserve_stock(self, product_id: int, qty: int) -> Inventory:
        """Reserve qty units atomically. Raises BadRequestException if insufficient stock."""
        inv = await self.repo.get_for_update(product_id)
        if inv is None:
            raise NotFoundException(detail=f"No inventory record for product {product_id}")
        if inv.available < qty:
            raise BadRequestException(
                detail=f"Insufficient stock for product {product_id}: "
                f"requested {qty}, available {inv.available}"
            )
        inv.reserved += qty
        await self.repo.session.flush()
        return inv

    async def confirm_reservation(self, product_id: int, qty: int) -> Inventory:
        """Confirm reservation: decrement quantity and reserved (called after payment)."""
        inv = await self.repo.get_for_update(product_id)
        if inv is None:
            raise NotFoundException(detail=f"No inventory record for product {product_id}")
        if inv.reserved < qty or inv.quantity < qty:
            raise BadRequestException(
                detail=f"Cannot confirm {qty} units for product {product_id}: "
                f"reserved={inv.reserved}, quantity={inv.quantity}"
            )
        inv.quantity -= qty
        inv.reserved -= qty
        await self.repo.session.flush()
        return inv

    async def release_reservation(self, product_id: int, qty: int) -> Inventory:
        """Release reservation: decrement reserved only (called on order cancel)."""
        inv = await self.repo.get_for_update(product_id)
        if inv is None:
            raise NotFoundException(detail=f"No inventory record for product {product_id}")
        inv.reserved = max(0, inv.reserved - qty)
        await self.repo.session.flush()
        return inv

    async def get_low_stock_products(self) -> list[Inventory]:
        """Return inventory rows where available < low_stock_threshold."""
        return await self.repo.get_low_stock()
