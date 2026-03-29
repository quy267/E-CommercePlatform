"""Cart API endpoints (all require authentication)."""

from fastapi import APIRouter, Depends, status

from src.auth.dependencies import get_current_active_user
from src.auth.models import User
from src.cart.dependencies import get_cart_service
from src.cart.schemas import AddToCartRequest, CartResponse, UpdateCartItemRequest
from src.cart.service import CartService

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
async def get_cart(
    user: User = Depends(get_current_active_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Get current user's cart with items and product details."""
    return await service.get_cart(user.id)


@router.post("/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
async def add_cart_item(
    data: AddToCartRequest,
    user: User = Depends(get_current_active_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Add a product to the cart. Updates quantity if product already in cart."""
    return await service.add_item(user.id, data.product_id, data.quantity)


@router.put("/items/{item_id}", response_model=CartResponse)
async def update_cart_item(
    item_id: int,
    data: UpdateCartItemRequest,
    user: User = Depends(get_current_active_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Update the quantity of a cart item."""
    return await service.update_item(user.id, item_id, data.quantity)


@router.delete("/items/{item_id}", response_model=CartResponse)
async def remove_cart_item(
    item_id: int,
    user: User = Depends(get_current_active_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Remove a single item from the cart."""
    return await service.remove_item(user.id, item_id)


@router.delete("", response_model=CartResponse)
async def clear_cart(
    user: User = Depends(get_current_active_user),
    service: CartService = Depends(get_cart_service),
) -> CartResponse:
    """Remove all items from the current user's cart."""
    return await service.clear_cart(user.id)
