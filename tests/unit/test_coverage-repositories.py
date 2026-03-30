"""Direct repository and dependency tests for coverage gaps.

Tests repository methods directly against the DB session to guarantee line coverage.
"""

import bcrypt
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User, UserRole
from src.cart.models import Cart, CartItem
from src.cart.repository import CartRepository
from src.orders.models import Order, OrderItem, OrderStatus
from src.orders.repository import OrderRepository
from src.products.models import Category, Product
from src.reviews.models import Review
from src.reviews.repository import ReviewRepository


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _seed_user(session: AsyncSession, email: str = "repo@test.com") -> User:
    hashed = bcrypt.hashpw(b"pass1234", bcrypt.gensalt()).decode()
    user = User(email=email, password_hash=hashed, full_name="Repo Test", role=UserRole.CUSTOMER)
    session.add(user)
    await session.flush()
    return user


async def _seed_product(session: AsyncSession, name: str = "RepoProd") -> Product:
    cat = Category(name=f"Cat-{name}", slug=f"cat-{name.lower()}")
    session.add(cat)
    await session.flush()
    prod = Product(name=name, slug=name.lower(), description="test", price=10.00, category_id=cat.id)
    session.add(prod)
    await session.flush()
    return prod


# ---------------------------------------------------------------------------
# CartRepository
# ---------------------------------------------------------------------------


async def test_cart_get_by_user_none(db_session: AsyncSession):
    """get_cart_by_user returns None when no cart exists."""
    repo = CartRepository(db_session)
    result = await repo.get_cart_by_user(999)
    assert result is None


async def test_cart_get_or_create(db_session: AsyncSession):
    """get_or_create_cart creates a new cart if none exists."""
    user = await _seed_user(db_session)
    repo = CartRepository(db_session)
    cart = await repo.get_or_create_cart(user.id)
    assert cart is not None
    assert cart.user_id == user.id


async def test_cart_add_and_get_item(db_session: AsyncSession):
    """add_item creates a CartItem and can be retrieved via get_cart_item."""
    user = await _seed_user(db_session)
    prod = await _seed_product(db_session)
    repo = CartRepository(db_session)

    cart = await repo.get_or_create_cart(user.id)
    cart_id = cart.id
    await repo.add_item(cart_id, prod.id, 3)

    # get_cart_item (separate query avoids expire issue)
    found = await repo.get_cart_item(cart_id, prod.id)
    assert found is not None
    assert found.quantity == 3
    item_id = found.id

    # get_cart_item_by_id
    found2 = await repo.get_cart_item_by_id(item_id)
    assert found2 is not None


async def test_cart_update_item_quantity(db_session: AsyncSession):
    """update_item_quantity changes the quantity."""
    user = await _seed_user(db_session)
    prod = await _seed_product(db_session)
    repo = CartRepository(db_session)

    cart = await repo.get_or_create_cart(user.id)
    item = await repo.add_item(cart.id, prod.id, 2)
    updated = await repo.update_item_quantity(item, 7)
    assert updated.quantity == 7


async def test_cart_remove_item(db_session: AsyncSession):
    """remove_item deletes the cart item."""
    user = await _seed_user(db_session)
    prod = await _seed_product(db_session)
    repo = CartRepository(db_session)

    cart = await repo.get_or_create_cart(user.id)
    item = await repo.add_item(cart.id, prod.id, 1)
    await repo.remove_item(item)

    found = await repo.get_cart_item_by_id(item.id)
    assert found is None


async def test_cart_clear(db_session: AsyncSession):
    """clear_cart removes all items."""
    user = await _seed_user(db_session)
    prod = await _seed_product(db_session)
    repo = CartRepository(db_session)

    cart = await repo.get_or_create_cart(user.id)
    cart_id = cart.id
    await repo.add_item(cart_id, prod.id, 1)
    await repo.clear_cart(cart_id)

    # Re-fetch to verify items cleared
    found = await repo.get_cart_item(cart_id, prod.id)
    assert found is None


async def test_cart_for_update_sqlite_fallback(db_session: AsyncSession):
    """get_cart_for_update falls back on SQLite (no FOR UPDATE)."""
    user = await _seed_user(db_session)
    repo = CartRepository(db_session)
    await repo.get_or_create_cart(user.id)

    result = await repo.get_cart_for_update(user.id)
    assert result is not None


# ---------------------------------------------------------------------------
# OrderRepository
# ---------------------------------------------------------------------------


async def test_order_list_by_user(db_session: AsyncSession):
    """list_by_user returns paginated orders for a user."""
    user = await _seed_user(db_session)
    prod = await _seed_product(db_session)
    repo = OrderRepository(db_session)

    order = await repo.create_order(
        user_id=user.id, total_amount=10.00,
        shipping_address={"street": "1 Main", "city": "Test", "country": "US"},
        items_data=[{"product_id": prod.id, "quantity": 1, "unit_price": 10.00}],
    )

    orders, total = await repo.list_by_user(user.id)
    assert total == 1
    assert len(orders) == 1


async def test_order_list_all(db_session: AsyncSession):
    """list_all returns all orders (admin view)."""
    user = await _seed_user(db_session)
    prod = await _seed_product(db_session)
    repo = OrderRepository(db_session)

    await repo.create_order(
        user_id=user.id, total_amount=20.00,
        shipping_address={"street": "2 Main", "city": "Test", "country": "US"},
        items_data=[{"product_id": prod.id, "quantity": 2, "unit_price": 10.00}],
    )

    orders, total = await repo.list_all()
    assert total >= 1


async def test_order_update_status(db_session: AsyncSession):
    """update_status changes order status and reloads with items."""
    user = await _seed_user(db_session)
    prod = await _seed_product(db_session)
    repo = OrderRepository(db_session)

    order = await repo.create_order(
        user_id=user.id, total_amount=10.00,
        shipping_address={"street": "1 Main", "city": "Test", "country": "US"},
        items_data=[{"product_id": prod.id, "quantity": 1, "unit_price": 10.00}],
    )

    updated = await repo.update_status(order, OrderStatus.CANCELLED)
    assert updated.status == OrderStatus.CANCELLED
    assert updated.items is not None


# ---------------------------------------------------------------------------
# ReviewRepository
# ---------------------------------------------------------------------------


async def test_review_crud(db_session: AsyncSession):
    """Test review create, list, update, delete, and rating aggregation."""
    user = await _seed_user(db_session)
    prod = await _seed_product(db_session)
    repo = ReviewRepository(db_session)

    # Create
    review = await repo.create(
        product_id=prod.id, user_id=user.id, rating=4, title="Good", content="Nice"
    )
    assert review.id is not None

    # Get by id
    found = await repo.get_by_id(review.id)
    assert found is not None

    # Get by product and user
    found2 = await repo.get_by_product_and_user(prod.id, user.id)
    assert found2 is not None

    # Update to approved
    updated = await repo.update(review, is_approved=True)
    assert updated.is_approved is True

    # List approved
    items, total = await repo.list_approved_by_product(prod.id)
    assert total == 1

    # Average rating
    avg, count = await repo.get_average_rating(prod.id)
    assert count == 1
    assert avg == 4.0

    # Delete
    await repo.delete(review)
    found3 = await repo.get_by_id(review.id)
    assert found3 is None


# ---------------------------------------------------------------------------
# Auth dependencies error paths
# ---------------------------------------------------------------------------


async def test_get_current_user_invalid_type(db_session: AsyncSession):
    """Access token with wrong type raises UnauthorizedException."""
    from src.auth.dependencies import get_current_user
    from src.auth.repository import UserRepository
    from src.core.exceptions import UnauthorizedException
    from src.core.security import create_refresh_token

    repo = UserRepository(db_session)
    # Pass a refresh token (type=refresh) instead of access token
    token = create_refresh_token({"sub": "1"})
    with pytest.raises(UnauthorizedException, match="Invalid token type"):
        await get_current_user(token=token, repo=repo)


async def test_get_current_user_missing_sub(db_session: AsyncSession):
    """Token without sub claim raises UnauthorizedException."""
    from src.auth.dependencies import get_current_user
    from src.auth.repository import UserRepository
    from src.core.exceptions import UnauthorizedException
    from src.core.security import create_access_token

    repo = UserRepository(db_session)
    token = create_access_token({"no_sub": "oops"})
    with pytest.raises(UnauthorizedException, match="Invalid token payload"):
        await get_current_user(token=token, repo=repo)


async def test_get_current_user_not_found(db_session: AsyncSession):
    """Token with nonexistent user ID raises UnauthorizedException."""
    from src.auth.dependencies import get_current_user
    from src.auth.repository import UserRepository
    from src.core.exceptions import UnauthorizedException
    from src.core.security import create_access_token

    repo = UserRepository(db_session)
    token = create_access_token({"sub": "99999"})
    with pytest.raises(UnauthorizedException, match="User not found"):
        await get_current_user(token=token, repo=repo)


async def test_get_current_user_inactive(db_session: AsyncSession):
    """Token for inactive user raises UnauthorizedException."""
    from src.auth.dependencies import get_current_user
    from src.auth.repository import UserRepository
    from src.core.exceptions import UnauthorizedException
    from src.core.security import create_access_token

    user = await _seed_user(db_session, "inactive_dep@test.com")
    user.is_active = False
    await db_session.flush()

    repo = UserRepository(db_session)
    token = create_access_token({"sub": str(user.id)})
    with pytest.raises(UnauthorizedException, match="Account is deactivated"):
        await get_current_user(token=token, repo=repo)
