"""Unit tests for ReviewService."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.exceptions import ConflictException, ForbiddenException, NotFoundException
from src.reviews.models import Review
from src.reviews.schemas import ReviewCreate, ReviewUpdate
from src.reviews.service import ReviewService


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_review(
    review_id: int = 1,
    product_id: int = 10,
    user_id: int = 5,
    rating: int = 4,
    title: str = "Great product",
    content: str = "Really enjoyed it.",
    is_approved: bool = False,
) -> MagicMock:
    rev = MagicMock(spec=Review)
    rev.id = review_id
    rev.product_id = product_id
    rev.user_id = user_id
    rev.rating = rating
    rev.title = title
    rev.content = content
    rev.is_approved = is_approved
    rev.created_at = datetime(2026, 1, 1)
    rev.updated_at = datetime(2026, 1, 1)
    return rev


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_repo():
    return AsyncMock()


@pytest.fixture
def service(mock_repo):
    return ReviewService(mock_repo)


# ---------------------------------------------------------------------------
# create_review
# ---------------------------------------------------------------------------


async def test_create_review_success(service, mock_repo):
    """Review created when no duplicate exists."""
    mock_repo.get_by_product_and_user.return_value = None
    created = _make_review()
    mock_repo.create.return_value = created

    data = ReviewCreate(rating=4, title="Great", content="Loved it")
    result = await service.create_review(product_id=10, user_id=5, data=data)

    assert result is created
    mock_repo.create.assert_called_once_with(
        product_id=10,
        user_id=5,
        rating=4,
        title="Great",
        content="Loved it",
    )


async def test_create_review_duplicate_raises(service, mock_repo):
    """Duplicate review (same user+product) raises ConflictException."""
    mock_repo.get_by_product_and_user.return_value = _make_review()

    with pytest.raises(ConflictException, match="already reviewed"):
        await service.create_review(
            product_id=10,
            user_id=5,
            data=ReviewCreate(rating=3, title="Meh", content="Ok"),
        )
    mock_repo.create.assert_not_called()


# ---------------------------------------------------------------------------
# list_reviews
# ---------------------------------------------------------------------------


async def test_list_reviews_only_approved(service, mock_repo):
    """list_reviews returns ReviewListResponse from repository approved list."""
    approved = _make_review(is_approved=True)
    mock_repo.list_approved_by_product.return_value = ([approved], 1)

    result = await service.list_reviews(product_id=10, skip=0, limit=20)

    assert result.total == 1
    assert len(result.items) == 1
    mock_repo.list_approved_by_product.assert_called_once_with(10, skip=0, limit=20)


async def test_list_reviews_empty(service, mock_repo):
    """list_reviews returns empty list when no approved reviews."""
    mock_repo.list_approved_by_product.return_value = ([], 0)

    result = await service.list_reviews(product_id=10)

    assert result.total == 0
    assert result.items == []


# ---------------------------------------------------------------------------
# update_review
# ---------------------------------------------------------------------------


async def test_update_review_owner_success(service, mock_repo):
    """Owner can update their review."""
    review = _make_review(user_id=5)
    updated = _make_review(user_id=5, rating=5, title="Updated")
    mock_repo.get_by_id.return_value = review
    mock_repo.update.return_value = updated

    result = await service.update_review(
        review_id=1, user_id=5, data=ReviewUpdate(rating=5, title="Updated")
    )

    assert result.rating == 5
    mock_repo.update.assert_called_once()


async def test_update_review_non_owner_raises(service, mock_repo):
    """Non-owner gets ForbiddenException."""
    review = _make_review(user_id=99)
    mock_repo.get_by_id.return_value = review

    with pytest.raises(ForbiddenException, match="own reviews"):
        await service.update_review(
            review_id=1, user_id=5, data=ReviewUpdate(rating=2)
        )


async def test_update_review_not_found_raises(service, mock_repo):
    mock_repo.get_by_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.update_review(
            review_id=999, user_id=5, data=ReviewUpdate(rating=3)
        )


# ---------------------------------------------------------------------------
# delete_review
# ---------------------------------------------------------------------------


async def test_delete_review_owner_success(service, mock_repo):
    """Owner can delete their review."""
    review = _make_review(user_id=5)
    mock_repo.get_by_id.return_value = review

    await service.delete_review(review_id=1, user_id=5, is_admin=False)

    mock_repo.delete.assert_called_once_with(review)


async def test_delete_review_admin_success(service, mock_repo):
    """Admin can delete any review."""
    review = _make_review(user_id=99)
    mock_repo.get_by_id.return_value = review

    await service.delete_review(review_id=1, user_id=1, is_admin=True)

    mock_repo.delete.assert_called_once_with(review)


async def test_delete_review_non_owner_raises(service, mock_repo):
    """Non-owner non-admin gets ForbiddenException."""
    review = _make_review(user_id=99)
    mock_repo.get_by_id.return_value = review

    with pytest.raises(ForbiddenException):
        await service.delete_review(review_id=1, user_id=5, is_admin=False)


async def test_delete_review_not_found_raises(service, mock_repo):
    mock_repo.get_by_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.delete_review(review_id=999, user_id=5)


# ---------------------------------------------------------------------------
# approve_review
# ---------------------------------------------------------------------------


async def test_approve_review_toggles_to_true(service, mock_repo):
    """approve_review toggles is_approved from False to True."""
    review = _make_review(is_approved=False)
    approved = _make_review(is_approved=True)
    mock_repo.get_by_id.return_value = review
    mock_repo.update.return_value = approved

    result = await service.approve_review(review_id=1)

    assert result.is_approved is True
    mock_repo.update.assert_called_once_with(review, is_approved=True)


async def test_approve_review_idempotent_when_already_approved(service, mock_repo):
    """approve_review on an already-approved review is a no-op (idempotent)."""
    review = _make_review(is_approved=True)
    mock_repo.get_by_id.return_value = review

    result = await service.approve_review(review_id=1)

    # No update needed — already approved
    assert result.is_approved is True
    mock_repo.update.assert_not_called()


async def test_reject_review_sets_unapproved(service, mock_repo):
    """reject_review sets is_approved=False."""
    review = _make_review(is_approved=True)
    unapproved = _make_review(is_approved=False)
    mock_repo.get_by_id.return_value = review
    mock_repo.update.return_value = unapproved

    result = await service.reject_review(review_id=1)

    assert result.is_approved is False
    mock_repo.update.assert_called_once_with(review, is_approved=False)


async def test_approve_review_not_found_raises(service, mock_repo):
    mock_repo.get_by_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.approve_review(review_id=999)


# ---------------------------------------------------------------------------
# get_rating
# ---------------------------------------------------------------------------


async def test_get_rating_aggregation(service, mock_repo):
    """get_rating returns avg and count from repository."""
    mock_repo.get_average_rating.return_value = (4.25, 8)

    avg, count = await service.get_rating(product_id=10)

    assert avg == 4.25
    assert count == 8
    mock_repo.get_average_rating.assert_called_once_with(10)


async def test_get_rating_no_reviews(service, mock_repo):
    """get_rating returns (None, 0) when no approved reviews."""
    mock_repo.get_average_rating.return_value = (None, 0)

    avg, count = await service.get_rating(product_id=10)

    assert avg is None
    assert count == 0
