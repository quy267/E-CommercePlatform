"""Cart data access layer."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.cart.models import Cart, CartItem


class CartRepository:
    """Async repository for Cart and CartItem CRUD operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_cart_by_user(self, user_id: int) -> Cart | None:
        """Fetch cart for user with items and product details eagerly loaded."""
        stmt = (
            select(Cart)
            .where(Cart.user_id == user_id)
            .options(selectinload(Cart.items).selectinload(CartItem.product))
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_cart_for_update(self, user_id: int) -> Cart | None:
        """SELECT FOR UPDATE on cart row to prevent concurrent order creation."""
        try:
            stmt = (
                select(Cart)
                .where(Cart.user_id == user_id)
                .with_for_update()
                .options(selectinload(Cart.items).selectinload(CartItem.product))
            )
            result = await self.session.execute(stmt)
        except Exception:
            # SQLite fallback — no FOR UPDATE support
            return await self.get_cart_by_user(user_id)
        return result.scalars().first()

    async def get_or_create_cart(self, user_id: int) -> Cart:
        """Fetch existing cart or create a new one for the user."""
        cart = await self.get_cart_by_user(user_id)
        if cart is None:
            cart = Cart(user_id=user_id)
            self.session.add(cart)
            await self.session.flush()
            await self.session.refresh(cart)
            # Load relationships on freshly created cart
            cart = await self.get_cart_by_user(user_id)  # type: ignore[assignment]
        return cart  # type: ignore[return-value]

    async def get_cart_item(self, cart_id: int, product_id: int) -> CartItem | None:
        """Find a cart item by cart and product."""
        stmt = select(CartItem).where(
            CartItem.cart_id == cart_id,
            CartItem.product_id == product_id,
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_cart_item_by_id(self, item_id: int) -> CartItem | None:
        """Fetch a cart item by primary key."""
        stmt = select(CartItem).where(CartItem.id == item_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def add_item(self, cart_id: int, product_id: int, quantity: int) -> CartItem:
        """Insert a new cart item and expire the parent cart to clear cached items."""
        item = CartItem(cart_id=cart_id, product_id=product_id, quantity=quantity)
        self.session.add(item)
        await self.session.flush()
        await self.session.refresh(item)
        # Expire the cart so that the next get_cart_by_user re-fetches items via selectinload
        cart_result = await self.session.get(Cart, cart_id)
        if cart_result is not None:
            self.session.expire(cart_result)
        return item

    async def update_item_quantity(self, item: CartItem, quantity: int) -> CartItem:
        """Update quantity on an existing cart item."""
        item.quantity = quantity
        await self.session.flush()
        await self.session.refresh(item)
        # Expire cart to ensure reload reflects updated item
        cart_result = await self.session.get(Cart, item.cart_id)
        if cart_result is not None:
            self.session.expire(cart_result)
        return item

    async def remove_item(self, item: CartItem) -> None:
        """Delete a single cart item and expire the parent cart."""
        cart_id = item.cart_id
        await self.session.delete(item)
        await self.session.flush()
        cart_result = await self.session.get(Cart, cart_id)
        if cart_result is not None:
            self.session.expire(cart_result)

    async def clear_cart(self, cart_id: int) -> None:
        """Delete all items from the cart and expire the cart object."""
        stmt = delete(CartItem).where(CartItem.cart_id == cart_id)
        await self.session.execute(stmt)
        await self.session.flush()
        cart_result = await self.session.get(Cart, cart_id)
        if cart_result is not None:
            self.session.expire(cart_result)
