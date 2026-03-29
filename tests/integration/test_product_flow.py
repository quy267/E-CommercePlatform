"""Integration tests for product and category endpoints."""

from decimal import Decimal

import pytest
from httpx import AsyncClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _register_admin(client: AsyncClient) -> str:
    """Register an admin user and return access token.

    Uses /auth/register (creates customer) then manually promotes via direct
    DB manipulation — but since integration tests use the real service layer,
    we register and then rely on a second user registered with admin role via
    the repo directly in the db_session fixture.

    Simpler approach: register normally, then use db_session to set role.
    """
    resp = await client.post("/auth/register", json={
        "email": "admin@example.com",
        "password": "password123",
        "full_name": "Admin User",
    })
    assert resp.status_code == 201
    return resp.json()["access_token"]


async def _promote_to_admin(db_session, email: str) -> None:
    """Promote a user to admin role via direct DB update."""
    from sqlalchemy import update
    from src.auth.models import User, UserRole
    stmt = update(User).where(User.email == email).values(role=UserRole.ADMIN)
    await db_session.execute(stmt)
    await db_session.flush()


async def _get_admin_token(client: AsyncClient, db_session) -> str:
    """Register + promote to admin, return access token."""
    token = await _register_admin(client)
    await _promote_to_admin(db_session, "admin@example.com")
    # Re-login to get token reflecting admin role
    resp = await client.post("/auth/login", json={
        "email": "admin@example.com",
        "password": "password123",
    })
    assert resp.status_code == 200
    return resp.json()["access_token"]


async def _create_category(client: AsyncClient, token: str, name: str = "Electronics") -> dict:
    resp = await client.post(
        "/categories",
        json={"name": name},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_product(
    client: AsyncClient,
    token: str,
    category_id: int,
    name: str = "Laptop Pro",
    price: str = "999.99",
) -> dict:
    resp = await client.post(
        "/products",
        json={
            "name": name,
            "description": "A great product",
            "price": price,
            "category_id": category_id,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# Category tests
# ---------------------------------------------------------------------------


async def test_list_categories_empty(client: AsyncClient):
    """GET /categories returns empty list initially."""
    resp = await client.get("/categories")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_create_category_admin(client: AsyncClient, db_session):
    """Admin can create a category."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token, "Electronics")
    assert cat["name"] == "Electronics"
    assert cat["slug"] == "electronics"
    assert cat["parent_id"] is None
    assert "id" in cat


async def test_create_category_requires_admin(client: AsyncClient):
    """Non-admin cannot create categories."""
    resp = await client.post("/auth/register", json={
        "email": "customer@example.com",
        "password": "password123",
        "full_name": "Customer",
    })
    token = resp.json()["access_token"]
    resp = await client.post(
        "/categories",
        json={"name": "Electronics"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


async def test_create_category_no_auth(client: AsyncClient):
    """Unauthenticated request to POST /categories returns 401."""
    resp = await client.post("/categories", json={"name": "Electronics"})
    assert resp.status_code == 401


async def test_create_duplicate_category(client: AsyncClient, db_session):
    """Creating duplicate category name returns 409."""
    token = await _get_admin_token(client, db_session)
    await _create_category(client, token, "Electronics")
    resp = await client.post(
        "/categories",
        json={"name": "Electronics"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 409


async def test_create_category_with_parent(client: AsyncClient, db_session):
    """Category can have a parent_id (one-level nesting)."""
    token = await _get_admin_token(client, db_session)
    parent = await _create_category(client, token, "Electronics")
    resp = await client.post(
        "/categories",
        json={"name": "Laptops", "parent_id": parent["id"]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    assert resp.json()["parent_id"] == parent["id"]


# ---------------------------------------------------------------------------
# Product CRUD tests
# ---------------------------------------------------------------------------


async def test_list_products_empty(client: AsyncClient):
    """GET /products returns empty list initially."""
    resp = await client.get("/products")
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["total"] == 0


async def test_create_and_get_product(client: AsyncClient, db_session):
    """Admin creates product; public can fetch it."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    product = await _create_product(client, token, cat["id"])

    assert product["name"] == "Laptop Pro"
    assert product["slug"] == "laptop-pro"
    assert Decimal(product["price"]) == Decimal("999.99")
    assert product["category_id"] == cat["id"]
    assert product["is_active"] is True

    # Public get by ID
    resp = await client.get(f"/products/{product['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == product["id"]


async def test_create_product_requires_admin(client: AsyncClient, db_session):
    """Customer cannot create products."""
    # Create category with admin first
    admin_token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, admin_token)

    # Register customer
    resp = await client.post("/auth/register", json={
        "email": "cust2@example.com",
        "password": "password123",
        "full_name": "Customer",
    })
    cust_token = resp.json()["access_token"]

    resp = await client.post(
        "/products",
        json={"name": "X", "price": "10.00", "category_id": cat["id"]},
        headers={"Authorization": f"Bearer {cust_token}"},
    )
    assert resp.status_code == 403


async def test_update_product(client: AsyncClient, db_session):
    """Admin can update product fields."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    product = await _create_product(client, token, cat["id"])

    resp = await client.put(
        f"/products/{product['id']}",
        json={"price": "1299.99", "is_active": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    updated = resp.json()
    assert Decimal(updated["price"]) == Decimal("1299.99")
    assert updated["is_active"] is False


async def test_delete_product(client: AsyncClient, db_session):
    """Admin can delete a product; subsequent GET returns 404."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    product = await _create_product(client, token, cat["id"])

    del_resp = await client.delete(
        f"/products/{product['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert del_resp.status_code == 204

    get_resp = await client.get(f"/products/{product['id']}")
    assert get_resp.status_code == 404


async def test_get_nonexistent_product(client: AsyncClient):
    """GET /products/9999 returns 404."""
    resp = await client.get("/products/9999")
    assert resp.status_code == 404


async def test_delete_product_requires_admin(client: AsyncClient, db_session):
    """Customer cannot delete products."""
    admin_token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, admin_token)
    product = await _create_product(client, admin_token, cat["id"])

    resp = await client.post("/auth/register", json={
        "email": "cust3@example.com",
        "password": "password123",
        "full_name": "Customer",
    })
    cust_token = resp.json()["access_token"]

    resp = await client.delete(
        f"/products/{product['id']}",
        headers={"Authorization": f"Bearer {cust_token}"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Filtering and search tests
# ---------------------------------------------------------------------------


async def test_filter_by_category(client: AsyncClient, db_session):
    """Products can be filtered by category_id."""
    token = await _get_admin_token(client, db_session)
    cat1 = await _create_category(client, token, "Cat1")
    cat2 = await _create_category(client, token, "Cat2")
    await _create_product(client, token, cat1["id"], name="Prod A")
    await _create_product(client, token, cat2["id"], name="Prod B")

    resp = await client.get(f"/products?category_id={cat1['id']}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "Prod A"


async def test_filter_by_price_range(client: AsyncClient, db_session):
    """Products filtered by min_price and max_price."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    await _create_product(client, token, cat["id"], name="Cheap", price="10.00")
    await _create_product(client, token, cat["id"], name="Mid", price="50.00")
    await _create_product(client, token, cat["id"], name="Expensive", price="200.00")

    resp = await client.get("/products?min_price=20&max_price=100")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "Mid"


async def test_search_by_name(client: AsyncClient, db_session):
    """Search query matches product name via ILIKE."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    await _create_product(client, token, cat["id"], name="Wireless Keyboard")
    await _create_product(client, token, cat["id"], name="USB Mouse")

    resp = await client.get("/products?q=keyboard")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["name"] == "Wireless Keyboard"


async def test_search_case_insensitive(client: AsyncClient, db_session):
    """Search is case-insensitive."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    await _create_product(client, token, cat["id"], name="Bluetooth Speaker")

    resp = await client.get("/products?q=BLUETOOTH")
    assert resp.status_code == 200
    assert resp.json()["total"] == 1


async def test_search_by_description(client: AsyncClient, db_session):
    """Search matches product description."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    resp = await client.post(
        "/products",
        json={
            "name": "Mystery Box",
            "description": "Contains a high-end gaming laptop inside",
            "price": "299.99",
            "category_id": cat["id"],
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201

    resp = await client.get("/products?q=gaming+laptop")
    assert resp.status_code == 200
    assert resp.json()["total"] == 1


# ---------------------------------------------------------------------------
# Pagination tests
# ---------------------------------------------------------------------------


async def test_pagination(client: AsyncClient, db_session):
    """Pagination returns correct skip/limit/total."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    for i in range(5):
        await _create_product(client, token, cat["id"], name=f"Product {i}")

    resp = await client.get("/products?skip=0&limit=3")
    data = resp.json()
    assert data["total"] == 5
    assert len(data["items"]) == 3
    assert data["skip"] == 0
    assert data["limit"] == 3

    resp2 = await client.get("/products?skip=3&limit=3")
    data2 = resp2.json()
    assert data2["total"] == 5
    assert len(data2["items"]) == 2


# ---------------------------------------------------------------------------
# Category products endpoint
# ---------------------------------------------------------------------------


async def test_get_category_products(client: AsyncClient, db_session):
    """GET /categories/{id}/products returns products in that category."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    await _create_product(client, token, cat["id"], name="Item A")
    await _create_product(client, token, cat["id"], name="Item B")

    resp = await client.get(f"/categories/{cat['id']}/products")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    names = {p["name"] for p in data["items"]}
    assert names == {"Item A", "Item B"}


async def test_get_category_products_invalid_category(client: AsyncClient):
    """GET /categories/9999/products returns 404."""
    resp = await client.get("/categories/9999/products")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Slug uniqueness
# ---------------------------------------------------------------------------


async def test_slug_uniqueness_on_duplicate_names(client: AsyncClient, db_session):
    """Two products with the same name get distinct slugs."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    p1 = await _create_product(client, token, cat["id"], name="Widget")
    p2 = await _create_product(client, token, cat["id"], name="Widget")
    assert p1["slug"] != p2["slug"]


# ---------------------------------------------------------------------------
# Invalid price validation
# ---------------------------------------------------------------------------


async def test_create_product_zero_price(client: AsyncClient, db_session):
    """Creating product with price=0 returns 422."""
    token = await _get_admin_token(client, db_session)
    cat = await _create_category(client, token)
    resp = await client.post(
        "/products",
        json={"name": "Free Item", "price": "0", "category_id": cat["id"]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


async def test_create_product_invalid_category(client: AsyncClient, db_session):
    """Creating product with non-existent category returns 404."""
    token = await _get_admin_token(client, db_session)
    resp = await client.post(
        "/products",
        json={"name": "Orphan Product", "price": "10.00", "category_id": 9999},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404
