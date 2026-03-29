"""Pydantic schemas for cart endpoints."""

from decimal import Decimal

from pydantic import BaseModel, Field


class AddToCartRequest(BaseModel):
    """Request body for adding a product to the cart."""

    product_id: int
    quantity: int = Field(gt=0, description="Must be greater than 0")


class UpdateCartItemRequest(BaseModel):
    """Request body for updating cart item quantity."""

    quantity: int = Field(gt=0, description="Must be greater than 0")


class CartItemResponse(BaseModel):
    """Single cart item with product details."""

    id: int
    product_id: int
    product_name: str
    product_price: Decimal
    product_is_active: bool
    quantity: int
    subtotal: Decimal

    model_config = {"from_attributes": True}


class CartResponse(BaseModel):
    """Full cart with computed totals."""

    id: int
    items: list[CartItemResponse]
    total: Decimal
    item_count: int

    model_config = {"from_attributes": True}
