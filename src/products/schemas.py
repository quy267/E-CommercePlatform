"""Pydantic schemas for products and categories."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator


class CategoryCreate(BaseModel):
    """Schema for creating a category."""

    name: str = Field(min_length=1, max_length=100)
    parent_id: int | None = None


class CategoryResponse(BaseModel):
    """Schema for category in responses."""

    id: int
    name: str
    slug: str
    parent_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ProductCreate(BaseModel):
    """Schema for creating a product."""

    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=10000)
    price: Decimal = Field(gt=0, decimal_places=2)
    category_id: int

    @field_validator("price")
    @classmethod
    def price_must_be_positive(cls, v: Decimal) -> Decimal:
        if v <= 0:
            raise ValueError("Price must be greater than 0")
        return v


class ProductUpdate(BaseModel):
    """Schema for updating a product (all fields optional)."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    price: Decimal | None = Field(default=None, gt=0)
    category_id: int | None = None
    is_active: bool | None = None

    @field_validator("price")
    @classmethod
    def price_must_be_positive(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and v <= 0:
            raise ValueError("Price must be greater than 0")
        return v


class ProductResponse(BaseModel):
    """Schema for product in responses."""

    id: int
    name: str
    slug: str
    description: str
    price: Decimal
    category_id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    category: CategoryResponse | None = None

    model_config = {"from_attributes": True}


class ProductListResponse(BaseModel):
    """Paginated list of products."""

    items: list[ProductResponse]
    total: int
    skip: int
    limit: int


class ProductSearchParams(BaseModel):
    """Query parameters for product listing and search."""

    q: str | None = Field(default=None, description="Full-text or fuzzy search query")
    category_id: int | None = None
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    skip: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)
