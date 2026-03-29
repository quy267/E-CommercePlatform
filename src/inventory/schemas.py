"""Pydantic schemas for the inventory domain."""

from pydantic import BaseModel, Field


class InventoryResponse(BaseModel):
    """Stock info for a product."""

    product_id: int
    quantity: int
    reserved: int
    available: int
    low_stock_threshold: int

    model_config = {"from_attributes": True}


class InventoryUpdate(BaseModel):
    """Admin payload for updating stock quantity or threshold."""

    quantity: int | None = Field(default=None, ge=0)
    low_stock_threshold: int | None = Field(default=None, ge=0)


class LowStockItem(BaseModel):
    """Low-stock product summary returned by /inventory/low-stock."""

    product_id: int
    quantity: int
    reserved: int
    available: int
    low_stock_threshold: int

    model_config = {"from_attributes": True}
