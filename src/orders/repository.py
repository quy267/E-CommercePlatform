"""Order data access layer."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.orders.models import Order, OrderItem, OrderStatus


class OrderRepository:
    """Async repository for Order CRUD and listing operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _with_items(self):
        """Base select loading order items and their products."""
        return select(Order).options(
            selectinload(Order.items).selectinload(OrderItem.product)
        )

    async def get_by_id(self, order_id: int) -> Order | None:
        """Fetch order by primary key with items and products eagerly loaded."""
        stmt = self._with_items().where(Order.id == order_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_by_user(
        self, user_id: int, *, skip: int = 0, limit: int = 20
    ) -> tuple[list[Order], int]:
        """List orders for a specific user with pagination. Items eagerly loaded."""
        count_stmt = (
            select(func.count()).select_from(Order).where(Order.user_id == user_id)
        )
        total = (await self.session.execute(count_stmt)).scalar_one()

        stmt = (
            select(Order)
            .where(Order.user_id == user_id)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        items = list(result.scalars().all())
        return items, total

    async def list_all(self, *, skip: int = 0, limit: int = 20) -> tuple[list[Order], int]:
        """List all orders (admin). Paginated. Items eagerly loaded."""
        count_stmt = select(func.count()).select_from(Order)
        total = (await self.session.execute(count_stmt)).scalar_one()

        stmt = (
            select(Order)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        items = list(result.scalars().all())
        return items, total

    async def create_order(
        self,
        user_id: int,
        total_amount: Decimal,
        shipping_address: dict,
        items_data: list[dict],
    ) -> Order:
        """Create an order with its items in a single flush.

        items_data: list of {product_id, quantity, unit_price}
        """
        order = Order(
            user_id=user_id,
            total_amount=total_amount,
            shipping_address=shipping_address,
            status=OrderStatus.PENDING,
        )
        self.session.add(order)
        await self.session.flush()

        for item in items_data:
            order_item = OrderItem(
                order_id=order.id,
                product_id=item["product_id"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
            )
            self.session.add(order_item)

        await self.session.flush()
        # Reload with relationships
        return await self.get_by_id(order.id)  # type: ignore[return-value]

    async def update_status(self, order: Order, new_status: OrderStatus) -> Order:
        """Set order status and flush. Reloads with items eagerly."""
        order.status = new_status
        await self.session.flush()
        # Re-fetch with selectinload to avoid MissingGreenlet on relationship access
        return await self.get_by_id(order.id)  # type: ignore[return-value]
