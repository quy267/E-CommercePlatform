"""Cart business logic."""

from decimal import Decimal

from src.cart.models import Cart, CartItem
from src.cart.repository import CartRepository
from src.cart.schemas import CartItemResponse, CartResponse
from src.core.exceptions import BadRequestException, ForbiddenException, NotFoundException
from src.products.repository import ProductRepository


class CartService:
    """Service for cart management with product validation."""

    def __init__(self, cart_repo: CartRepository, product_repo: ProductRepository) -> None:
        self.cart_repo = cart_repo
        self.product_repo = product_repo

    def _build_cart_response(self, cart: Cart) -> CartResponse:
        """Convert Cart ORM object to CartResponse with computed totals."""
        item_responses = []
        total = Decimal("0.00")
        for item in cart.items:
            subtotal = item.product.price * item.quantity
            total += subtotal
            item_responses.append(
                CartItemResponse(
                    id=item.id,
                    product_id=item.product_id,
                    product_name=item.product.name,
                    product_price=item.product.price,
                    product_is_active=item.product.is_active,
                    quantity=item.quantity,
                    subtotal=subtotal,
                )
            )
        return CartResponse(
            id=cart.id,
            items=item_responses,
            total=total,
            item_count=len(item_responses),
        )

    async def get_cart(self, user_id: int) -> CartResponse:
        """Return the user's cart. Creates empty cart if none exists."""
        cart = await self.cart_repo.get_or_create_cart(user_id)
        return self._build_cart_response(cart)

    async def add_item(self, user_id: int, product_id: int, quantity: int) -> CartResponse:
        """Add product to cart or increment quantity if already present."""
        product = await self.product_repo.get_by_id(product_id)
        if product is None:
            raise NotFoundException(detail=f"Product {product_id} not found")
        if not product.is_active:
            raise BadRequestException(detail=f"Product {product_id} is not available")

        cart = await self.cart_repo.get_or_create_cart(user_id)
        existing = await self.cart_repo.get_cart_item(cart.id, product_id)
        if existing is not None:
            await self.cart_repo.update_item_quantity(existing, existing.quantity + quantity)
        else:
            await self.cart_repo.add_item(cart.id, product_id, quantity)

        # Reload cart with updated items
        updated_cart = await self.cart_repo.get_cart_by_user(user_id)
        return self._build_cart_response(updated_cart)  # type: ignore[arg-type]

    async def update_item(self, user_id: int, item_id: int, quantity: int) -> CartResponse:
        """Update quantity of a specific cart item. Validates ownership."""
        item = await self._get_owned_item(user_id, item_id)
        await self.cart_repo.update_item_quantity(item, quantity)
        cart = await self.cart_repo.get_cart_by_user(user_id)
        return self._build_cart_response(cart)  # type: ignore[arg-type]

    async def remove_item(self, user_id: int, item_id: int) -> CartResponse:
        """Remove a single item from the cart. Validates ownership."""
        item = await self._get_owned_item(user_id, item_id)
        await self.cart_repo.remove_item(item)
        cart = await self.cart_repo.get_cart_by_user(user_id)
        return self._build_cart_response(cart)  # type: ignore[arg-type]

    async def clear_cart(self, user_id: int) -> CartResponse:
        """Remove all items from the user's cart."""
        cart = await self.cart_repo.get_or_create_cart(user_id)
        await self.cart_repo.clear_cart(cart.id)
        cart = await self.cart_repo.get_cart_by_user(user_id)
        return self._build_cart_response(cart)  # type: ignore[arg-type]

    async def get_cart_items_for_order(self, user_id: int) -> list[CartItem]:
        """Return raw CartItem list for order creation."""
        cart = await self.cart_repo.get_cart_by_user(user_id)
        if cart is None:
            return []
        return cart.items

    async def get_cart_items_for_order_locked(self, user_id: int) -> list[CartItem]:
        """Return cart items with row lock (prevents double-order race)."""
        cart = await self.cart_repo.get_cart_for_update(user_id)
        if cart is None:
            return []
        return cart.items

    async def _get_owned_item(self, user_id: int, item_id: int) -> CartItem:
        """Fetch cart item and verify it belongs to the user's cart."""
        item = await self.cart_repo.get_cart_item_by_id(item_id)
        if item is None:
            raise NotFoundException(detail=f"Cart item {item_id} not found")
        cart = await self.cart_repo.get_cart_by_user(user_id)
        if cart is None or item.cart_id != cart.id:
            raise ForbiddenException(detail="Cart item does not belong to your cart")
        return item
