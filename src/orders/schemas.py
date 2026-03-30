"""Pydantic schemas for order endpoints."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from src.orders.models import OrderStatus


class ShippingAddress(BaseModel):
    """Required shipping address fields."""

    street: str = Field(min_length=1, max_length=500)
    city: str = Field(min_length=1, max_length=255)
    state: str = Field(default="", max_length=255)
    zip_code: str = Field(default="", max_length=20)
    country: str = Field(min_length=1, max_length=100)


class CreateOrderRequest(BaseModel):
    """Request body for creating an order from the cart."""

    shipping_address: ShippingAddress


class OrderItemResponse(BaseModel):
    """Single order line item with product snapshot."""

    id: int
    product_id: int
    product_name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal

    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    """Summary order representation (list view)."""

    id: int
    status: OrderStatus
    total_amount: Decimal
    item_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class OrderDetailResponse(BaseModel):
    """Full order detail including items."""

    id: int
    status: OrderStatus
    total_amount: Decimal
    shipping_address: dict
    items: list[OrderItemResponse]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OrderListResponse(BaseModel):
    """Paginated list of orders."""

    items: list[OrderResponse]
    total: int
    skip: int
    limit: int


class UpdateOrderStatusRequest(BaseModel):
    """Admin request to change order status."""

    status: OrderStatus
