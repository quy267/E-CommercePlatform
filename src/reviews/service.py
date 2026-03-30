"""Reviews business logic — create, moderate, aggregate."""

from sqlalchemy.exc import IntegrityError

from src.core.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from src.reviews.models import Review
from src.reviews.repository import ReviewRepository
from src.reviews.schemas import ReviewCreate, ReviewListResponse, ReviewUpdate


class ReviewService:
    """Service for review management, moderation, and rating aggregation."""

    def __init__(self, repo: ReviewRepository) -> None:
        self.repo = repo

    async def create_review(
        self, product_id: int, user_id: int, data: ReviewCreate
    ) -> Review:
        """Create a review. Requires authentication; one review per user per product."""
        # Check for duplicate before insert to give a clear error
        existing = await self.repo.get_by_product_and_user(product_id, user_id)
        if existing is not None:
            raise ConflictException(
                detail="You have already reviewed this product"
            )
        try:
            return await self.repo.create(
                product_id=product_id,
                user_id=user_id,
                rating=data.rating,
                title=data.title,
                content=data.content,
            )
        except IntegrityError:
            raise ConflictException(detail="You have already reviewed this product")

    async def list_reviews(
        self, product_id: int, skip: int = 0, limit: int = 20
    ) -> ReviewListResponse:
        """Return paginated approved reviews for a product."""
        items, total = await self.repo.list_approved_by_product(
            product_id, skip=skip, limit=limit
        )
        return ReviewListResponse(items=items, total=total, skip=skip, limit=limit)

    async def update_review(
        self, review_id: int, user_id: int, data: ReviewUpdate
    ) -> Review:
        """Update a review — only the owner may edit."""
        review = await self._get_or_404(review_id)
        if review.user_id != user_id:
            raise ForbiddenException(detail="You can only edit your own reviews")
        updates = {k: v for k, v in data.model_dump().items() if v is not None}
        if updates:
            review = await self.repo.update(review, **updates)
        return review

    async def delete_review(
        self, review_id: int, user_id: int, is_admin: bool = False
    ) -> None:
        """Delete a review — owner or admin only."""
        review = await self._get_or_404(review_id)
        if not is_admin and review.user_id != user_id:
            raise ForbiddenException(detail="You can only delete your own reviews")
        await self.repo.delete(review)

    async def approve_review(self, review_id: int) -> Review:
        """Set is_approved=True (admin only). Idempotent."""
        review = await self._get_or_404(review_id)
        if not review.is_approved:
            review = await self.repo.update(review, is_approved=True)
        return review

    async def reject_review(self, review_id: int) -> Review:
        """Set is_approved=False (admin only). Idempotent."""
        review = await self._get_or_404(review_id)
        if review.is_approved:
            review = await self.repo.update(review, is_approved=False)
        return review

    async def get_rating(self, product_id: int) -> tuple[float | None, int]:
        """Return (average_rating, review_count) from approved reviews via SQL."""
        return await self.repo.get_average_rating(product_id)

    async def _get_or_404(self, review_id: int) -> Review:
        review = await self.repo.get_by_id(review_id)
        if review is None:
            raise NotFoundException(detail=f"Review {review_id} not found")
        return review
