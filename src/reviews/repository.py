"""Reviews data access layer — CRUD, aggregation, pagination."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.reviews.models import Review


class ReviewRepository:
    """Async repository for Review CRUD and SQL aggregations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, review_id: int) -> Review | None:
        """Fetch review by primary key."""
        stmt = select(Review).where(Review.id == review_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_product_and_user(
        self, product_id: int, user_id: int
    ) -> Review | None:
        """Fetch the review a specific user left for a product (for duplicate check)."""
        stmt = select(Review).where(
            Review.product_id == product_id,
            Review.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_approved_by_product(
        self, product_id: int, *, skip: int = 0, limit: int = 20
    ) -> tuple[list[Review], int]:
        """Return paginated approved reviews for a product plus total count."""
        base_filter = (
            Review.product_id == product_id,
            Review.is_approved == True,  # noqa: E712
        )

        count_stmt = (
            select(func.count())
            .select_from(Review)
            .where(*base_filter)
        )
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar_one()

        stmt = (
            select(Review)
            .where(*base_filter)
            .order_by(Review.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all()), total

    async def get_average_rating(
        self, product_id: int
    ) -> tuple[float | None, int]:
        """Return (avg_rating, count) from approved reviews via SQL aggregation."""
        stmt = select(
            func.avg(Review.rating),
            func.count(Review.id),
        ).where(
            Review.product_id == product_id,
            Review.is_approved == True,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        row = result.one()
        avg = float(row[0]) if row[0] is not None else None
        count = row[1]
        return avg, count

    async def create(
        self,
        product_id: int,
        user_id: int,
        rating: int,
        title: str,
        content: str,
    ) -> Review:
        """Insert a new review (unapproved by default)."""
        review = Review(
            product_id=product_id,
            user_id=user_id,
            rating=rating,
            title=title,
            content=content,
            is_approved=False,
        )
        self.session.add(review)
        await self.session.flush()
        await self.session.refresh(review)
        return review

    async def update(self, review: Review, **fields) -> Review:
        """Update review fields in-place."""
        for key, value in fields.items():
            if value is not None:
                setattr(review, key, value)
        await self.session.flush()
        await self.session.refresh(review)
        return review

    async def delete(self, review: Review) -> None:
        """Hard-delete a review."""
        await self.session.delete(review)
        await self.session.flush()
