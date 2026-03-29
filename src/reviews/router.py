"""Reviews API endpoints — CRUD, moderation, and rating aggregation."""

from fastapi import APIRouter, Depends, Query, status

from src.auth.dependencies import get_current_active_user, require_admin
from src.auth.models import User
from src.reviews.dependencies import get_review_service
from src.reviews.schemas import (
    RatingResponse,
    ReviewCreate,
    ReviewListResponse,
    ReviewResponse,
    ReviewUpdate,
)
from src.reviews.service import ReviewService

router = APIRouter(tags=["reviews"])


# ---------------------------------------------------------------------------
# Product-scoped review endpoints
# ---------------------------------------------------------------------------


@router.get("/products/{product_id}/reviews", response_model=ReviewListResponse)
async def list_reviews(
    product_id: int,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    service: ReviewService = Depends(get_review_service),
) -> ReviewListResponse:
    """List approved reviews for a product (public, paginated)."""
    return await service.list_reviews(product_id, skip=skip, limit=limit)


@router.post(
    "/products/{product_id}/reviews",
    response_model=ReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_review(
    product_id: int,
    data: ReviewCreate,
    current_user: User = Depends(get_current_active_user),
    service: ReviewService = Depends(get_review_service),
) -> ReviewResponse:
    """Submit a review for a product (authenticated users only)."""
    return await service.create_review(product_id, current_user.id, data)


@router.get("/products/{product_id}/rating", response_model=RatingResponse)
async def get_rating(
    product_id: int,
    service: ReviewService = Depends(get_review_service),
) -> RatingResponse:
    """Get average rating and review count for a product (public)."""
    avg, count = await service.get_rating(product_id)
    return RatingResponse(
        product_id=product_id,
        average_rating=avg,
        review_count=count,
    )


# ---------------------------------------------------------------------------
# Direct review endpoints
# ---------------------------------------------------------------------------


@router.put("/reviews/{review_id}", response_model=ReviewResponse)
async def update_review(
    review_id: int,
    data: ReviewUpdate,
    current_user: User = Depends(get_current_active_user),
    service: ReviewService = Depends(get_review_service),
) -> ReviewResponse:
    """Edit a review — owner only."""
    return await service.update_review(review_id, current_user.id, data)


@router.delete("/reviews/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(
    review_id: int,
    current_user: User = Depends(get_current_active_user),
    service: ReviewService = Depends(get_review_service),
) -> None:
    """Delete a review — owner or admin."""
    from src.auth.models import UserRole
    is_admin = current_user.role == UserRole.ADMIN
    await service.delete_review(review_id, current_user.id, is_admin=is_admin)


@router.put(
    "/reviews/{review_id}/approve",
    response_model=ReviewResponse,
    dependencies=[Depends(require_admin)],
)
async def approve_review(
    review_id: int,
    service: ReviewService = Depends(get_review_service),
) -> ReviewResponse:
    """Toggle approval status for a review (admin only)."""
    return await service.approve_review(review_id)
