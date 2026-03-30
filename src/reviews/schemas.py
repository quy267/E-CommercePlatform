"""Pydantic schemas for the reviews domain."""

from datetime import datetime

from pydantic import BaseModel, Field


class ReviewCreate(BaseModel):
    """Payload for creating a new review."""

    rating: int = Field(ge=1, le=5)
    title: str = Field(default="", max_length=255)
    content: str = Field(default="", max_length=5000)


class ReviewUpdate(BaseModel):
    """Payload for editing an existing review (owner only)."""

    rating: int | None = Field(default=None, ge=1, le=5)
    title: str | None = Field(default=None, max_length=255)
    content: str | None = Field(default=None, max_length=5000)


class ReviewResponse(BaseModel):
    """Public-facing review data."""

    id: int
    product_id: int
    user_id: int
    rating: int
    title: str
    content: str
    is_approved: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ReviewListResponse(BaseModel):
    """Paginated list of reviews."""

    items: list[ReviewResponse]
    total: int
    skip: int
    limit: int


class RatingResponse(BaseModel):
    """Aggregated rating for a product."""

    product_id: int
    average_rating: float | None  # None when no approved reviews exist
    review_count: int
