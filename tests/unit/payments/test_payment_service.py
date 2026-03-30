"""Unit tests for PaymentService."""

import uuid
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import BadRequestException, ConflictException, NotFoundException
from src.orders.models import Order, OrderItem, OrderStatus
from src.payments.models import Payment, PaymentStatus
from src.payments.service import PaymentService


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_product(product_id: int = 1, name: str = "Widget", price: Decimal = Decimal("10.00")):
    p = MagicMock()
    p.id = product_id
    p.name = name
    p.price = price
    return p


def _make_order_item(
    product_id: int = 1,
    quantity: int = 2,
    unit_price: Decimal = Decimal("10.00"),
) -> MagicMock:
    item = MagicMock(spec=OrderItem)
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
    order.items = items or [_make_order_item()]
    return order


def _make_payment(
    order_id: int = 1,
    status: PaymentStatus = PaymentStatus.PENDING,
    stripe_session_id: str = "cs_test_123",
    payment_intent_id: str | None = "pi_test_456",
    amount: Decimal = Decimal("20.00"),
) -> MagicMock:
    payment = MagicMock(spec=Payment)
    payment.id = uuid.uuid4()
    payment.order_id = order_id
    payment.status = status
    payment.stripe_session_id = stripe_session_id
    payment.stripe_payment_intent_id = payment_intent_id
    payment.amount = amount
    payment.currency = "usd"
    return payment


def _make_stripe_session(session_id: str = "cs_test_123", url: str = "https://checkout.stripe.com/pay/cs_test_123"):
    session = MagicMock()
    session.id = session_id
    session.url = url
    return session


def _make_stripe_event(
    event_id: str = "evt_test_001",
    event_type: str = "checkout.session.completed",
    data_object: dict | None = None,
) -> MagicMock:
    event = MagicMock()
    event.__getitem__ = lambda self, key: {
        "id": event_id,
        "type": event_type,
        "data": {"object": data_object or {"id": "cs_test_123", "payment_intent": "pi_test_456"}},
    }[key]
    return event


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_payment_repo():
    return AsyncMock()


@pytest.fixture
def mock_event_repo():
    return AsyncMock()


@pytest.fixture
def mock_order_repo():
    return AsyncMock()


@pytest.fixture
def service(mock_payment_repo, mock_event_repo, mock_order_repo):
    return PaymentService(mock_payment_repo, mock_event_repo, mock_order_repo)


# ---------------------------------------------------------------------------
# create_checkout
# ---------------------------------------------------------------------------


async def test_create_checkout_success(service, mock_payment_repo, mock_order_repo):
    """Checkout inserts a pending payment record first, then calls Stripe."""
    order = _make_order()
    mock_order_repo.get_by_id.return_value = order

    # DB insert is called BEFORE Stripe; returns a payment with placeholder session_id
    payment = _make_payment(stripe_session_id="pending")
    mock_payment_repo.create.return_value = payment
    # Provide a mock session object so flush() on payment.stripe_session_id works
    mock_payment_repo.session = AsyncMock()

    mock_session = _make_stripe_session()

    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        result = await service.create_checkout(order_id=1, user_id=1)

    assert result.session_id == "cs_test_123"
    assert result.checkout_url == "https://checkout.stripe.com/pay/cs_test_123"
    mock_payment_repo.create.assert_called_once()
    call_kwargs = mock_payment_repo.create.call_args[1]
    assert call_kwargs["order_id"] == 1
    # DB insert uses "pending" placeholder; Stripe session_id set after create()
    assert call_kwargs["stripe_session_id"] == "pending"


async def test_create_checkout_order_not_found(service, mock_order_repo):
    """Checkout raises NotFoundException when order does not exist."""
    mock_order_repo.get_by_id.return_value = None

    with pytest.raises(NotFoundException, match="Order 99 not found"):
        await service.create_checkout(order_id=99, user_id=1)


async def test_create_checkout_wrong_user(service, mock_order_repo):
    """Checkout raises BadRequestException when order belongs to another user."""
    order = _make_order(user_id=99)
    mock_order_repo.get_by_id.return_value = order

    with pytest.raises(BadRequestException, match="does not belong"):
        await service.create_checkout(order_id=1, user_id=1)


async def test_create_checkout_order_not_pending(service, mock_order_repo):
    """Checkout raises BadRequestException when order is not in pending status."""
    order = _make_order(status=OrderStatus.PAID)
    mock_order_repo.get_by_id.return_value = order

    with pytest.raises(BadRequestException, match="not in pending status"):
        await service.create_checkout(order_id=1, user_id=1)


async def test_create_checkout_already_paid(service, mock_payment_repo, mock_order_repo):
    """Checkout raises ConflictException when DB insert fails due to duplicate order_id."""
    from sqlalchemy.exc import IntegrityError

    order = _make_order()
    mock_order_repo.get_by_id.return_value = order
    # Simulate unique constraint violation on order_id
    mock_payment_repo.create.side_effect = IntegrityError(None, None, Exception("UNIQUE constraint failed"))

    with pytest.raises(ConflictException, match="payment already exists"):
        await service.create_checkout(order_id=1, user_id=1)


# ---------------------------------------------------------------------------
# process_webhook_event — checkout.session.completed
# ---------------------------------------------------------------------------


async def test_process_webhook_completed(service, mock_payment_repo, mock_event_repo, mock_order_repo):
    """Completed checkout updates payment to completed and order to paid."""
    mock_event_repo.try_insert.return_value = True  # first time — not a duplicate
    payment = _make_payment(status=PaymentStatus.PENDING)
    mock_payment_repo.get_by_session_id.return_value = payment
    order = _make_order(status=OrderStatus.PENDING)
    mock_order_repo.get_by_id.return_value = order

    event = _make_stripe_event(
        event_type="checkout.session.completed",
        data_object={"id": "cs_test_123", "payment_intent": "pi_test_456"},
    )

    await service.process_webhook_event(event)

    mock_payment_repo.update_status.assert_called_once_with(
        payment, PaymentStatus.COMPLETED, payment_intent_id="pi_test_456"
    )
    mock_order_repo.update_status.assert_called_once_with(order, OrderStatus.PAID)
    mock_event_repo.try_insert.assert_called_once_with("evt_test_001", "checkout.session.completed")


async def test_process_webhook_duplicate_event(service, mock_event_repo, mock_payment_repo):
    """Duplicate event_id returns early without reprocessing."""
    mock_event_repo.try_insert.return_value = False  # already processed

    event = _make_stripe_event()
    await service.process_webhook_event(event)

    mock_payment_repo.update_status.assert_not_called()
    mock_event_repo.try_insert.assert_called_once()


# ---------------------------------------------------------------------------
# process_webhook_event — checkout.session.expired
# ---------------------------------------------------------------------------


async def test_process_webhook_expired(service, mock_payment_repo, mock_event_repo, mock_order_repo):
    """Expired checkout session marks payment as failed."""
    mock_event_repo.try_insert.return_value = True  # first time — not a duplicate
    payment = _make_payment(status=PaymentStatus.PENDING)
    mock_payment_repo.get_by_session_id.return_value = payment
    order = _make_order(status=OrderStatus.PENDING)
    mock_order_repo.get_by_id.return_value = order

    event = _make_stripe_event(
        event_type="checkout.session.expired",
        data_object={"id": "cs_test_123"},
    )

    await service.process_webhook_event(event)

    mock_payment_repo.update_status.assert_called_once_with(payment, PaymentStatus.FAILED)
    mock_event_repo.try_insert.assert_called_once()


# ---------------------------------------------------------------------------
# get_payment_status
# ---------------------------------------------------------------------------


async def test_get_payment_status_found(service, mock_payment_repo):
    """Returns PaymentResponse when payment exists."""
    payment = MagicMock(spec=Payment)
    payment.id = uuid.uuid4()
    payment.order_id = 1
    payment.status = PaymentStatus.COMPLETED
    payment.amount = Decimal("20.00")
    payment.currency = "usd"
    payment.stripe_session_id = "cs_test_123"
    payment.stripe_payment_intent_id = "pi_test_456"
    from datetime import datetime
    payment.created_at = datetime(2026, 1, 1)
    payment.updated_at = datetime(2026, 1, 1)
    mock_payment_repo.get_by_order_id.return_value = payment

    result = await service.get_payment_status(order_id=1, user_id=1, is_admin=True)
    assert result.status == PaymentStatus.COMPLETED
    assert result.order_id == 1


async def test_get_payment_status_not_found(service, mock_payment_repo):
    """Raises NotFoundException when no payment for order."""
    mock_payment_repo.get_by_order_id.return_value = None

    with pytest.raises(NotFoundException, match="No payment found for order 99"):
        await service.get_payment_status(order_id=99, user_id=1, is_admin=True)


# ---------------------------------------------------------------------------
# refund
# ---------------------------------------------------------------------------


async def test_refund_success(service, mock_payment_repo):
    """Refund calls stripe.Refund.create and updates payment to refunded."""
    payment = _make_payment(status=PaymentStatus.COMPLETED, payment_intent_id="pi_test_456")
    mock_payment_repo.get_by_order_id.return_value = payment

    mock_refund = MagicMock()
    mock_refund.id = "re_test_789"

    with patch("src.payments.service.stripe.Refund.create", return_value=mock_refund):
        result = await service.refund(order_id=1)

    assert result.refund_id == "re_test_789"
    assert result.status == PaymentStatus.REFUNDED
    mock_payment_repo.update_status.assert_called_once_with(payment, PaymentStatus.REFUNDED)


async def test_refund_not_found(service, mock_payment_repo):
    """Refund raises NotFoundException when no payment for order."""
    mock_payment_repo.get_by_order_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.refund(order_id=99)


async def test_refund_not_completed(service, mock_payment_repo):
    """Refund raises BadRequestException when payment is not completed."""
    payment = _make_payment(status=PaymentStatus.PENDING)
    mock_payment_repo.get_by_order_id.return_value = payment

    with pytest.raises(BadRequestException, match="Cannot refund payment"):
        await service.refund(order_id=1)
