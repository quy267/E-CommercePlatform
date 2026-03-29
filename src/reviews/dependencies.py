"""FastAPI dependencies for the reviews domain."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.infra.database import get_session
from src.reviews.repository import ReviewRepository
from src.reviews.service import ReviewService


def get_review_repo(session: AsyncSession = Depends(get_session)) -> ReviewRepository:
    """Dependency for ReviewRepository."""
    return ReviewRepository(session)


def get_review_service(
    repo: ReviewRepository = Depends(get_review_repo),
) -> ReviewService:
    """Dependency for ReviewService."""
    return ReviewService(repo)
