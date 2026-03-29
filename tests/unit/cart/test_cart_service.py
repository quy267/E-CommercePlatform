"""Unit tests for CartService."""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.cart.models import Cart, CartItem
from src.cart.service import CartService
from src.core.exceptions import BadRequestException, ForbiddenException, NotFoundException
from src.products.models import Product


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_product(
    product_id: int = 1,
    name: str = "Widget",
    price: Decimal = Decimal("10.00"),
    is_active: bool = True,
) -> MagicMock:
    p = MagicMock(spec=Product)
    p.id = product_id
    p.name = name
    p.price = price
    p.is_active = is_active
    return p


def _make_cart_item(
    item_id: int = 1,
    cart_id: int = 1,
    product_id: int = 1,
    quantity: int = 2,
    product: MagicMock | None = None,
) -> MagicMock:
    item = MagicMock(spec=CartItem)
    item.id = item_id
    item.cart_id = cart_id
    item.product_id = product_id
    item.quantity = quantity
    item.product = product or _make_product(product_id)
    return item


def _make_cart(cart_id: int = 1, user_id: int = 1, items: list | None = None) -> MagicMock:
    cart = MagicMock(spec=Cart)
    cart.id = cart_id
    cart.user_id = user_id
    cart.items = items or []
    return cart


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_cart_repo():
    return AsyncMock()


@pytest.fixture
def mock_product_repo():
    return AsyncMock()


@pytest.fixture
def service(mock_cart_repo, mock_product_repo):
    return CartService(mock_cart_repo, mock_product_repo)


# ---------------------------------------------------------------------------
# get_cart
# ---------------------------------------------------------------------------


async def test_get_cart_empty(service, mock_cart_repo):
    """get_cart returns empty cart response when no items."""
    cart = _make_cart(items=[])
    mock_cart_repo.get_or_create_cart.return_value = cart

    result = await service.get_cart(user_id=1)

    assert result.id == 1
    assert result.items == []
    assert result.total == Decimal("0.00")
    assert result.item_count == 0


async def test_get_cart_with_items(service, mock_cart_repo):
    """get_cart computes total and item_count correctly."""
    product = _make_product(price=Decimal("5.00"))
    item = _make_cart_item(quantity=3, product=product)
    cart = _make_cart(items=[item])
    mock_cart_repo.get_or_create_cart.return_value = cart

    result = await service.get_cart(user_id=1)

    assert result.item_count == 1
    assert result.total == Decimal("15.00")
    assert result.items[0].subtotal == Decimal("15.00")
    assert result.items[0].product_price == Decimal("5.00")


# ---------------------------------------------------------------------------
# add_item
# ---------------------------------------------------------------------------


async def test_add_item_new_product(service, mock_cart_repo, mock_product_repo):
    """Adding a new product to cart creates a CartItem."""
    product = _make_product()
    mock_product_repo.get_by_id.return_value = product

    cart = _make_cart(items=[])
    mock_cart_repo.get_or_create_cart.return_value = cart
    mock_cart_repo.get_cart_item.return_value = None  # not in cart yet

    new_item = _make_cart_item(quantity=2, product=product)
    updated_cart = _make_cart(items=[new_item])
    mock_cart_repo.get_cart_by_user.return_value = updated_cart

    result = await service.add_item(user_id=1, product_id=1, quantity=2)

    mock_cart_repo.add_item.assert_called_once_with(cart.id, 1, 2)
    assert result.item_count == 1


async def test_add_item_existing_product_updates_quantity(service, mock_cart_repo, mock_product_repo):
    """Adding a product already in cart increments quantity."""
    product = _make_product()
    mock_product_repo.get_by_id.return_value = product

    existing_item = _make_cart_item(quantity=3, product=product)
    cart = _make_cart(items=[existing_item])
    mock_cart_repo.get_or_create_cart.return_value = cart
    mock_cart_repo.get_cart_item.return_value = existing_item

    updated_item = _make_cart_item(quantity=5, product=product)
    updated_cart = _make_cart(items=[updated_item])
    mock_cart_repo.get_cart_by_user.return_value = updated_cart

    result = await service.add_item(user_id=1, product_id=1, quantity=2)

    # Should update with 3 + 2 = 5
    mock_cart_repo.update_item_quantity.assert_called_once_with(existing_item, 5)
    mock_cart_repo.add_item.assert_not_called()
    assert result.items[0].quantity == 5


async def test_add_item_product_not_found(service, mock_cart_repo, mock_product_repo):
    """Adding non-existent product raises NotFoundException."""
    mock_product_repo.get_by_id.return_value = None

    with pytest.raises(NotFoundException, match="not found"):
        await service.add_item(user_id=1, product_id=999, quantity=1)


async def test_add_item_inactive_product(service, mock_cart_repo, mock_product_repo):
    """Adding inactive product raises BadRequestException."""
    product = _make_product(is_active=False)
    mock_product_repo.get_by_id.return_value = product

    with pytest.raises(BadRequestException, match="not available"):
        await service.add_item(user_id=1, product_id=1, quantity=1)


# ---------------------------------------------------------------------------
# update_item
# ---------------------------------------------------------------------------


async def test_update_item_success(service, mock_cart_repo):
    """update_item changes quantity and returns updated cart."""
    item = _make_cart_item(quantity=2)
    cart = _make_cart(items=[item])
    mock_cart_repo.get_cart_item_by_id.return_value = item
    mock_cart_repo.get_cart_by_user.return_value = cart

    # First call returns cart for ownership check, second for response build
    mock_cart_repo.get_cart_by_user.side_effect = [cart, cart]

    result = await service.update_item(user_id=1, item_id=1, quantity=5)

    mock_cart_repo.update_item_quantity.assert_called_once_with(item, 5)


async def test_update_item_not_found(service, mock_cart_repo):
    """update_item raises NotFoundException for unknown item_id."""
    mock_cart_repo.get_cart_item_by_id.return_value = None

    with pytest.raises(NotFoundException, match="Cart item"):
        await service.update_item(user_id=1, item_id=999, quantity=3)


async def test_update_item_wrong_user(service, mock_cart_repo):
    """update_item raises ForbiddenException when item belongs to another user."""
    # Item belongs to cart_id=2, user's cart is cart_id=1
    item = _make_cart_item(cart_id=2)
    user_cart = _make_cart(cart_id=1, user_id=1)

    mock_cart_repo.get_cart_item_by_id.return_value = item
    mock_cart_repo.get_cart_by_user.return_value = user_cart

    with pytest.raises(ForbiddenException):
        await service.update_item(user_id=1, item_id=1, quantity=3)


# ---------------------------------------------------------------------------
# remove_item
# ---------------------------------------------------------------------------


async def test_remove_item_success(service, mock_cart_repo):
    """remove_item deletes item and returns updated cart."""
    item = _make_cart_item()
    cart = _make_cart(items=[])
    mock_cart_repo.get_cart_item_by_id.return_value = item
    mock_cart_repo.get_cart_by_user.side_effect = [cart, cart]

    await service.remove_item(user_id=1, item_id=1)

    mock_cart_repo.remove_item.assert_called_once_with(item)


async def test_remove_item_not_found(service, mock_cart_repo):
    """remove_item raises NotFoundException for unknown item."""
    mock_cart_repo.get_cart_item_by_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.remove_item(user_id=1, item_id=999)


# ---------------------------------------------------------------------------
# clear_cart
# ---------------------------------------------------------------------------


async def test_clear_cart(service, mock_cart_repo):
    """clear_cart removes all items."""
    cart = _make_cart(items=[])
    mock_cart_repo.get_or_create_cart.return_value = cart
    mock_cart_repo.get_cart_by_user.return_value = cart

    result = await service.clear_cart(user_id=1)

    mock_cart_repo.clear_cart.assert_called_once_with(cart.id)
    assert result.items == []
    assert result.total == Decimal("0.00")


# ---------------------------------------------------------------------------
# get_cart_items_for_order
# ---------------------------------------------------------------------------


async def test_get_cart_items_for_order_returns_items(service, mock_cart_repo):
    """get_cart_items_for_order returns raw CartItem list."""
    items = [_make_cart_item(), _make_cart_item(item_id=2, product_id=2)]
    cart = _make_cart(items=items)
    mock_cart_repo.get_cart_by_user.return_value = cart

    result = await service.get_cart_items_for_order(user_id=1)

    assert len(result) == 2


async def test_get_cart_items_for_order_no_cart(service, mock_cart_repo):
    """get_cart_items_for_order returns empty list when no cart."""
    mock_cart_repo.get_cart_by_user.return_value = None

    result = await service.get_cart_items_for_order(user_id=1)

    assert result == []
