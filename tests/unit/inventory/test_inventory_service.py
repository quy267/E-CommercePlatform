"""Unit tests for InventoryService."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.exceptions import BadRequestException, NotFoundException
from src.inventory.models import Inventory
from src.inventory.schemas import InventoryUpdate
from src.inventory.service import InventoryService


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_inventory(
    product_id: int = 1,
    quantity: int = 100,
    reserved: int = 10,
    low_stock_threshold: int = 10,
) -> MagicMock:
    inv = MagicMock(spec=Inventory)
    inv.product_id = product_id
    inv.quantity = quantity
    inv.reserved = reserved
    inv.low_stock_threshold = low_stock_threshold
    # Simulate @property available
    type(inv).available = property(lambda self: self.quantity - self.reserved)
    return inv


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_repo():
    repo = AsyncMock()
    # Expose session.flush as AsyncMock for mutations
    repo.session = AsyncMock()
    return repo


@pytest.fixture
def service(mock_repo):
    return InventoryService(mock_repo)


# ---------------------------------------------------------------------------
# get_stock
# ---------------------------------------------------------------------------


async def test_get_stock_returns_inventory(service, mock_repo):
    inv = _make_inventory()
    mock_repo.get_by_product_id.return_value = inv

    result = await service.get_stock(product_id=1)

    assert result is inv
    mock_repo.get_by_product_id.assert_called_once_with(1)


async def test_get_stock_not_found_raises(service, mock_repo):
    mock_repo.get_by_product_id.return_value = None

    with pytest.raises(NotFoundException, match="No inventory record"):
        await service.get_stock(product_id=999)


# ---------------------------------------------------------------------------
# reserve_stock
# ---------------------------------------------------------------------------


async def test_reserve_stock_success(service, mock_repo):
    """Reserve succeeds when available >= requested."""
    inv = _make_inventory(quantity=50, reserved=5)  # available=45
    mock_repo.get_for_update.return_value = inv

    await service.reserve_stock(product_id=1, qty=10)

    assert inv.reserved == 15  # 5 + 10
    mock_repo.session.flush.assert_called_once()


async def test_reserve_stock_exact_available(service, mock_repo):
    """Reserve succeeds when qty == available."""
    inv = _make_inventory(quantity=20, reserved=5)  # available=15
    mock_repo.get_for_update.return_value = inv

    await service.reserve_stock(product_id=1, qty=15)

    assert inv.reserved == 20


async def test_reserve_stock_insufficient_raises(service, mock_repo):
    """Reserve raises BadRequestException when requested > available."""
    inv = _make_inventory(quantity=10, reserved=8)  # available=2
    mock_repo.get_for_update.return_value = inv

    with pytest.raises(BadRequestException, match="Insufficient stock"):
        await service.reserve_stock(product_id=1, qty=5)


async def test_reserve_stock_product_not_found_raises(service, mock_repo):
    mock_repo.get_for_update.return_value = None

    with pytest.raises(NotFoundException):
        await service.reserve_stock(product_id=999, qty=1)


# ---------------------------------------------------------------------------
# confirm_reservation
# ---------------------------------------------------------------------------


async def test_confirm_reservation_decrements_quantity_and_reserved(service, mock_repo):
    """Confirm reduces both quantity and reserved."""
    inv = _make_inventory(quantity=50, reserved=10)
    mock_repo.get_for_update.return_value = inv

    await service.confirm_reservation(product_id=1, qty=10)

    assert inv.quantity == 40  # 50 - 10
    assert inv.reserved == 0   # 10 - 10
    mock_repo.session.flush.assert_called_once()


async def test_confirm_reservation_not_found_raises(service, mock_repo):
    mock_repo.get_for_update.return_value = None

    with pytest.raises(NotFoundException):
        await service.confirm_reservation(product_id=999, qty=1)


# ---------------------------------------------------------------------------
# release_reservation
# ---------------------------------------------------------------------------


async def test_release_reservation_decrements_reserved(service, mock_repo):
    """Release reduces reserved without touching quantity."""
    inv = _make_inventory(quantity=50, reserved=20)
    mock_repo.get_for_update.return_value = inv

    await service.release_reservation(product_id=1, qty=10)

    assert inv.reserved == 10  # 20 - 10
    assert inv.quantity == 50  # unchanged
    mock_repo.session.flush.assert_called_once()


async def test_release_reservation_clamps_to_zero(service, mock_repo):
    """Release clamps reserved to 0 if qty exceeds current reserved."""
    inv = _make_inventory(quantity=50, reserved=3)
    mock_repo.get_for_update.return_value = inv

    await service.release_reservation(product_id=1, qty=10)

    assert inv.reserved == 0


async def test_release_reservation_not_found_raises(service, mock_repo):
    mock_repo.get_for_update.return_value = None

    with pytest.raises(NotFoundException):
        await service.release_reservation(product_id=999, qty=1)


# ---------------------------------------------------------------------------
# update_stock (admin)
# ---------------------------------------------------------------------------


async def test_update_stock_quantity(service, mock_repo):
    """Admin can update quantity."""
    inv = _make_inventory(quantity=50, reserved=5)
    mock_repo.get_by_product_id.return_value = inv
    updated = _make_inventory(quantity=200, reserved=5)
    mock_repo.update.return_value = updated

    result = await service.update_stock(product_id=1, data=InventoryUpdate(quantity=200))

    mock_repo.update.assert_called_once_with(inv, quantity=200)
    assert result.quantity == 200


async def test_update_stock_threshold(service, mock_repo):
    """Admin can update low_stock_threshold."""
    inv = _make_inventory(quantity=50, reserved=5)
    mock_repo.get_by_product_id.return_value = inv
    updated = _make_inventory(quantity=50, reserved=5, low_stock_threshold=25)
    mock_repo.update.return_value = updated

    result = await service.update_stock(
        product_id=1, data=InventoryUpdate(low_stock_threshold=25)
    )

    mock_repo.update.assert_called_once_with(inv, low_stock_threshold=25)
    assert result.low_stock_threshold == 25


async def test_update_stock_quantity_below_reserved_raises(service, mock_repo):
    """Setting quantity below reserved raises BadRequestException."""
    inv = _make_inventory(quantity=50, reserved=20)
    mock_repo.get_by_product_id.return_value = inv

    with pytest.raises(BadRequestException, match="below reserved"):
        await service.update_stock(product_id=1, data=InventoryUpdate(quantity=10))


async def test_update_stock_not_found_raises(service, mock_repo):
    mock_repo.get_by_product_id.return_value = None

    with pytest.raises(NotFoundException):
        await service.update_stock(product_id=999, data=InventoryUpdate(quantity=100))


# ---------------------------------------------------------------------------
# get_low_stock_products
# ---------------------------------------------------------------------------


async def test_get_low_stock_products(service, mock_repo):
    """Returns all items where available < threshold."""
    low1 = _make_inventory(product_id=1, quantity=5, reserved=2, low_stock_threshold=10)
    low2 = _make_inventory(product_id=2, quantity=3, reserved=0, low_stock_threshold=10)
    mock_repo.get_low_stock.return_value = [low1, low2]

    result = await service.get_low_stock_products()

    assert len(result) == 2
    assert result[0].product_id == 1
    assert result[1].product_id == 2


async def test_get_low_stock_products_empty(service, mock_repo):
    mock_repo.get_low_stock.return_value = []

    result = await service.get_low_stock_products()

    assert result == []
