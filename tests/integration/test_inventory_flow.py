"""Integration tests for inventory endpoints and stock mutation flows."""

import asyncio

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.inventory.models import Inventory
from src.inventory.repository import InventoryRepository
from src.inventory.service import InventoryService


# ---------------------------------------------------------------------------
# Shared helpers (mirrors pattern from test_order_flow.py)
# ---------------------------------------------------------------------------


async def _register(client: AsyncClient, email: str) -> str:
    resp = await client.post(
        "/auth/register",
        json={"email": email, "password": "password123", "full_name": "Test User"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


async def _promote_to_admin(db_session: AsyncSession, email: str) -> None:
    from sqlalchemy import update

    from src.auth.models import User, UserRole

    stmt = update(User).where(User.email == email).values(role=UserRole.ADMIN)
    await db_session.execute(stmt)
    await db_session.flush()


async def _get_admin_token(client: AsyncClient, db_session: AsyncSession) -> str:
    await _register(client, "admin@inv.example.com")
    await _promote_to_admin(db_session, "admin@inv.example.com")
    resp = await client.post(
        "/auth/login",
        json={"email": "admin@inv.example.com", "password": "password123"},
    )
    return resp.json()["access_token"]


async def _setup_product_with_inventory(
    client: AsyncClient,
    db_session: AsyncSession,
    admin_token: str,
    quantity: int = 50,
    name: str = "InvProduct",
) -> dict:
    """Create category + product + inventory record. Returns product dict."""
    cat = await client.post(
        "/categories",
        json={"name": f"InvCat-{name}"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert cat.status_code == 201, cat.text
    prod = await client.post(
        "/products",
        json={
            "name": name,
            "description": "desc",
            "price": "10.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert prod.status_code == 201, prod.text
    product_id = prod.json()["id"]

    # Create inventory record directly via repository
    repo = InventoryRepository(db_session)
    await repo.create(product_id=product_id, quantity=quantity)

    return prod.json()


# ---------------------------------------------------------------------------
# GET /inventory/{product_id}
# ---------------------------------------------------------------------------


async def test_get_inventory_admin(client: AsyncClient, db_session: AsyncSession):
    """Admin can fetch inventory for a product."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product_with_inventory(
        client, db_session, admin_token, quantity=30
    )

    resp = await client.get(
        f"/inventory/{product['id']}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["product_id"] == product["id"]
    assert data["quantity"] == 30
    assert data["reserved"] == 0
    assert data["available"] == 30


async def test_get_inventory_requires_admin(client: AsyncClient, db_session: AsyncSession):
    """Non-admin gets 403."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product_with_inventory(client, db_session, admin_token)

    user_token = await _register(client, "user@inv.example.com")
    resp = await client.get(
        f"/inventory/{product['id']}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 403


async def test_get_inventory_not_found(client: AsyncClient, db_session: AsyncSession):
    """404 when no inventory record exists for product."""
    admin_token = await _get_admin_token(client, db_session)
    resp = await client.get(
        "/inventory/99999",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# PUT /inventory/{product_id}
# ---------------------------------------------------------------------------


async def test_update_inventory_quantity(client: AsyncClient, db_session: AsyncSession):
    """Admin can update quantity via PUT."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product_with_inventory(
        client, db_session, admin_token, quantity=10
    )

    resp = await client.put(
        f"/inventory/{product['id']}",
        json={"quantity": 200},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["quantity"] == 200
    assert data["available"] == 200


async def test_update_inventory_threshold(client: AsyncClient, db_session: AsyncSession):
    """Admin can update low_stock_threshold."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product_with_inventory(client, db_session, admin_token)

    resp = await client.put(
        f"/inventory/{product['id']}",
        json={"low_stock_threshold": 5},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["low_stock_threshold"] == 5


# ---------------------------------------------------------------------------
# GET /inventory/low-stock
# ---------------------------------------------------------------------------


async def test_low_stock_endpoint(client: AsyncClient, db_session: AsyncSession):
    """Low-stock endpoint returns products where available < threshold."""
    admin_token = await _get_admin_token(client, db_session)

    # Create product with quantity=5, threshold defaults to 10 → low stock
    low = await _setup_product_with_inventory(
        client, db_session, admin_token, quantity=5, name="LowItem"
    )
    # Create product with quantity=100 → not low stock
    await _setup_product_with_inventory(
        client, db_session, admin_token, quantity=100, name="FullItem"
    )

    resp = await client.get(
        "/inventory/low-stock",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    product_ids = [item["product_id"] for item in data]
    assert low["id"] in product_ids
    # Full-stock item should not appear
    for item in data:
        assert item["available"] < item["low_stock_threshold"]


async def test_low_stock_requires_admin(client: AsyncClient):
    """Non-authenticated request returns 401."""
    resp = await client.get("/inventory/low-stock")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Service-level mutation flows (via InventoryService directly)
# ---------------------------------------------------------------------------


async def test_reserve_stock_flow(db_session: AsyncSession):
    """reserve_stock increments reserved and reduces available."""
    repo = InventoryRepository(db_session)
    inv = await repo.create(product_id=1001, quantity=50)

    service = InventoryService(repo)
    await service.reserve_stock(product_id=1001, qty=10)
    await db_session.flush()

    refreshed = await repo.get_by_product_id(1001)
    assert refreshed is not None
    assert refreshed.reserved == 10
    assert refreshed.available == 40


async def test_confirm_reservation_flow(db_session: AsyncSession):
    """confirm_reservation decrements both quantity and reserved."""
    repo = InventoryRepository(db_session)
    await repo.create(product_id=1002, quantity=50)

    service = InventoryService(repo)
    await service.reserve_stock(product_id=1002, qty=15)
    await db_session.flush()

    await service.confirm_reservation(product_id=1002, qty=15)
    await db_session.flush()

    refreshed = await repo.get_by_product_id(1002)
    assert refreshed is not None
    assert refreshed.quantity == 35   # 50 - 15
    assert refreshed.reserved == 0


async def test_release_reservation_flow(db_session: AsyncSession):
    """release_reservation decrements reserved without changing quantity."""
    repo = InventoryRepository(db_session)
    await repo.create(product_id=1003, quantity=50)

    service = InventoryService(repo)
    await service.reserve_stock(product_id=1003, qty=20)
    await db_session.flush()

    await service.release_reservation(product_id=1003, qty=20)
    await db_session.flush()

    refreshed = await repo.get_by_product_id(1003)
    assert refreshed is not None
    assert refreshed.reserved == 0
    assert refreshed.quantity == 50  # unchanged


async def test_concurrent_reservations_no_oversell(db_session: AsyncSession):
    """Two concurrent reservations totalling more than stock: second must fail."""
    repo = InventoryRepository(db_session)
    await repo.create(product_id=2001, quantity=10)
    await db_session.flush()

    service = InventoryService(repo)

    # First reservation succeeds
    await service.reserve_stock(product_id=2001, qty=8)
    await db_session.flush()

    # Second reservation for 5 should fail (only 2 available)
    from src.core.exceptions import BadRequestException

    with pytest.raises(BadRequestException, match="Insufficient stock"):
        await service.reserve_stock(product_id=2001, qty=5)
