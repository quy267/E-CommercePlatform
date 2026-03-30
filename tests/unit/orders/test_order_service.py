"""Unit tests for OrderService."""

from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.cart.models import CartItem
from src.core.exceptions import BadRequestException, ForbiddenException, NotFoundException
from src.orders.models import Order, OrderItem, OrderStatus
from src.orders.schemas import CreateOrderRequest, ShippingAddress
from src.orders.service import OrderService, VALID_TRANSITIONS


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_product(product_id: int = 1, name: str = "Widget", price: Decimal = Decimal("10.00")):
    p = MagicMock()
    p.id = product_id
    p.name = name
    p.price = price
    p.is_active = True
    return p


def _make_cart_item(
    item_id: int = 1,
    product_id: int = 1,
    quantity: int = 2,
    price: Decimal = Decimal("10.00"),
) -> MagicMock:
    item = MagicMock(spec=CartItem)
    item.id = item_id
    item.product_id = product_id
    item.quantity = quantity
    item.product = _make_product(product_id, price=price)
    return item


def _make_order_item(
    item_id: int = 1,
    product_id: int = 1,
    quantity: int = 2,
    unit_price: Decimal = Decimal("10.00"),
) -> MagicMock:
    item = MagicMock(spec=OrderItem)
    item.id = item_id
    item.product_id = product_id
    item.quantity = quantity
    item.unit_price = unit_price
    item.product = _make_product(product_id, price=unit_price)
    return item


def _make_order(
    order_id: int = 1,
    user_id: int = 1,
    status: OrderStatus = OrderStatus.PENDING,
    total: Decimal = Decimal("20.00"),
    items: list | None = None,
) -> MagicMock:
    order = MagicMock(spec=Order)
    order.id = order_id
    order.user_id = user_id
    order.status = status
    order.total_amount = total
    order.shipping_address = {"street": "1 Main St", "city": "NYC", "country": "US"}
    order.items = items or []
    order.created_at = datetime(2026, 1, 1)
    order.updated_at = datetime(2026, 1, 1)
    return order


def _make_shipping() -> ShippingAddress:
    return ShippingAddress(street="1 Main St", city="NYC", country="US")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_order_repo():
    return AsyncMock()


@pytest.fixture
def mock_cart_service():
    return AsyncMock()


@pytest.fixture
def service(mock_order_repo, mock_cart_service):
    return OrderService(mock_order_repo, mock_cart_service)


# ---------------------------------------------------------------------------
# create_order
# ---------------------------------------------------------------------------


async def test_create_order_success(service, mock_order_repo, mock_cart_service):
    """Create order snapshots prices and clears cart."""
    cart_items = [
        _make_cart_item(item_id=1, product_id=1, quantity=2, price=Decimal("15.00")),
        _make_cart_item(item_id=2, product_id=2, quantity=1, price=Decimal("30.00")),
    ]
    mock_cart_service.get_cart_items_for_order_locked.return_value = cart_items

    order_items = [
        _make_order_item(item_id=1, product_id=1, quantity=2, unit_price=Decimal("15.00")),
        _make_order_item(item_id=2, product_id=2, quantity=1, unit_price=Decimal("30.00")),
    ]
    expected_total = Decimal("60.00")  # 2*15 + 1*30
    order = _make_order(total=expected_total, items=order_items)
    mock_order_repo.create_order.return_value = order

    data = CreateOrderRequest(shipping_address=_make_shipping())
    result = await service.create_order(user_id=1, data=data)

    # Verify create_order called with correct total
    call_kwargs = mock_order_repo.create_order.call_args[1]
    assert call_kwargs["total_amount"] == expected_total
    assert call_kwargs["user_id"] == 1

    # Cart cleared after order
    mock_cart_service.clear_cart.assert_called_once_with(1)
    assert result.total_amount == expected_total


async def test_create_order_empty_cart(service, mock_cart_service):
    """Creating order from empty cart raises BadRequestException."""
    mock_cart_service.get_cart_items_for_order_locked.return_value = []

    with pytest.raises(BadRequestException, match="empty cart"):
        await service.create_order(
            user_id=1,
            data=CreateOrderRequest(shipping_address=_make_shipping()),
        )


async def test_create_order_price_snapshot(service, mock_order_repo, mock_cart_service):
    """unit_price in order items must equal product price at order time."""
    price_at_order_time = Decimal("99.99")
    cart_items = [_make_cart_item(quantity=1, price=price_at_order_time)]
    mock_cart_service.get_cart_items_for_order_locked.return_value = cart_items

    order_item = _make_order_item(unit_price=price_at_order_time, quantity=1)
    order = _make_order(total=price_at_order_time, items=[order_item])
    mock_order_repo.create_order.return_value = order

    await service.create_order(
        user_id=1,
        data=CreateOrderRequest(shipping_address=_make_shipping()),
    )

    call_kwargs = mock_order_repo.create_order.call_args[1]
    assert call_kwargs["items_data"][0]["unit_price"] == price_at_order_time


# ---------------------------------------------------------------------------
# get_order
# ---------------------------------------------------------------------------


async def test_get_order_owner_access(service, mock_order_repo):
    """Owner can fetch their own order."""
    order = _make_order(user_id=1)
    mock_order_repo.get_by_id.return_value = order

    result = await service.get_order(user_id=1, order_id=1, is_admin=False)
    assert result.id == 1


async def test_get_order_admin_access(service, mock_order_repo):
    """Admin can fetch any order."""
    order = _make_order(user_id=99)
    mock_order_repo.get_by_id.return_value = order

    result = await service.get_order(user_id=1, order_id=1, is_admin=True)
    assert result.id == 1


async def test_get_order_forbidden(service, mock_order_repo):
    """Non-owner non-admin gets ForbiddenException."""
    order = _make_order(user_id=99)
    mock_order_repo.get_by_id.return_value = order

    with pytest.raises(ForbiddenException):
        await service.get_order(user_id=1, order_id=1, is_admin=False)


async def test_get_order_not_found(service, mock_order_repo):
    """Unknown order_id raises NotFoundException."""
    mock_order_repo.get_by_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.get_order(user_id=1, order_id=999, is_admin=False)


# ---------------------------------------------------------------------------
# list_orders
# ---------------------------------------------------------------------------


async def test_list_orders_customer_sees_own(service, mock_order_repo):
    """Customer listing uses list_by_user."""
    mock_order_repo.list_by_user.return_value = ([], 0)

    result = await service.list_orders(user_id=1, is_admin=False)

    mock_order_repo.list_by_user.assert_called_once()
    mock_order_repo.list_all.assert_not_called()
    assert result.total == 0


async def test_list_orders_admin_sees_all(service, mock_order_repo):
    """Admin listing uses list_all."""
    mock_order_repo.list_all.return_value = ([], 0)

    result = await service.list_orders(user_id=1, is_admin=True)

    mock_order_repo.list_all.assert_called_once()
    mock_order_repo.list_by_user.assert_not_called()


# ---------------------------------------------------------------------------
# update_status (admin)
# ---------------------------------------------------------------------------


async def test_update_status_valid_transition(service, mock_order_repo):
    """paid → shipped is a valid transition via admin update."""
    order = _make_order(status=OrderStatus.PAID)
    updated_order = _make_order(status=OrderStatus.SHIPPED)
    mock_order_repo.get_by_id.return_value = order
    mock_order_repo.update_status.return_value = updated_order

    result = await service.update_status(order_id=1, new_status=OrderStatus.SHIPPED)
    assert result.status == OrderStatus.SHIPPED
    mock_order_repo.update_status.assert_called_once_with(order, OrderStatus.SHIPPED)


async def test_update_status_paid_blocked(service, mock_order_repo):
    """Admin cannot set status to PAID directly (must come from webhook)."""
    with pytest.raises(BadRequestException, match="payment webhook"):
        await service.update_status(order_id=1, new_status=OrderStatus.PAID)

    # update_status should not even query the DB when PAID is requested
    mock_order_repo.get_by_id.assert_not_called()


async def test_update_status_invalid_transition(service, mock_order_repo):
    """paid → cancelled is rejected."""
    order = _make_order(status=OrderStatus.PAID)
    mock_order_repo.get_by_id.return_value = order

    with pytest.raises(BadRequestException, match="Cannot transition"):
        await service.update_status(order_id=1, new_status=OrderStatus.CANCELLED)


async def test_update_status_delivered_is_terminal(service, mock_order_repo):
    """delivered → any is rejected."""
    order = _make_order(status=OrderStatus.DELIVERED)
    mock_order_repo.get_by_id.return_value = order

    with pytest.raises(BadRequestException):
        await service.update_status(order_id=1, new_status=OrderStatus.SHIPPED)


async def test_update_status_full_chain(service, mock_order_repo):
    """paid→shipped→delivered all valid via admin update_status.

    PAID comes from webhook, not admin update_status, so the chain starts from PAID.
    """
    transitions = [
        (OrderStatus.PAID, OrderStatus.SHIPPED),
        (OrderStatus.SHIPPED, OrderStatus.DELIVERED),
    ]
    for current, target in transitions:
        order = _make_order(status=current)
        updated = _make_order(status=target)
        mock_order_repo.get_by_id.return_value = order
        mock_order_repo.update_status.return_value = updated
        result = await service.update_status(order_id=1, new_status=target)
        assert result.status == target


# ---------------------------------------------------------------------------
# cancel_order
# ---------------------------------------------------------------------------


async def test_cancel_pending_order_success(service, mock_order_repo):
    """Owner can cancel a pending order."""
    order = _make_order(user_id=1, status=OrderStatus.PENDING)
    cancelled = _make_order(user_id=1, status=OrderStatus.CANCELLED)
    mock_order_repo.get_by_id.return_value = order
    mock_order_repo.update_status.return_value = cancelled

    result = await service.cancel_order(user_id=1, order_id=1)
    assert result.status == OrderStatus.CANCELLED


async def test_cancel_non_pending_order_rejected(service, mock_order_repo):
    """Cancelling a paid order raises BadRequestException."""
    order = _make_order(user_id=1, status=OrderStatus.PAID)
    mock_order_repo.get_by_id.return_value = order

    with pytest.raises(BadRequestException, match="Cannot transition"):
        await service.cancel_order(user_id=1, order_id=1)


async def test_cancel_order_wrong_user(service, mock_order_repo):
    """Another user cannot cancel the order."""
    order = _make_order(user_id=99, status=OrderStatus.PENDING)
    mock_order_repo.get_by_id.return_value = order

    with pytest.raises(ForbiddenException):
        await service.cancel_order(user_id=1, order_id=1)


async def test_cancel_order_not_found(service, mock_order_repo):
    """Cancelling nonexistent order raises NotFoundException."""
    mock_order_repo.get_by_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.cancel_order(user_id=1, order_id=999)


# ---------------------------------------------------------------------------
# VALID_TRANSITIONS completeness
# ---------------------------------------------------------------------------


def test_valid_transitions_covers_all_statuses():
    """Every OrderStatus is represented as a key in VALID_TRANSITIONS."""
    for status in OrderStatus:
        assert status in VALID_TRANSITIONS, f"{status} missing from VALID_TRANSITIONS"


def test_cancelled_is_terminal():
    assert VALID_TRANSITIONS[OrderStatus.CANCELLED] == set()


def test_delivered_is_terminal():
    assert VALID_TRANSITIONS[OrderStatus.DELIVERED] == set()
