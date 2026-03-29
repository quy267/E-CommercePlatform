"""Integration tests for cart endpoints."""

from decimal import Decimal

import pytest
from httpx import AsyncClient


# ---------------------------------------------------------------------------
# Helpers (reuse pattern from test_product_flow.py)
# ---------------------------------------------------------------------------


async def _register_user(client: AsyncClient, email: str = "user@example.com") -> str:
    resp = await client.post(
        "/auth/register",
        json={"email": email, "password": "password123", "full_name": "Test User"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


async def _promote_to_admin(db_session, email: str) -> None:
    from sqlalchemy import update

    from src.auth.models import User, UserRole

    stmt = update(User).where(User.email == email).values(role=UserRole.ADMIN)
    await db_session.execute(stmt)
    await db_session.flush()


async def _get_admin_token(client: AsyncClient, db_session) -> str:
    token = await _register_user(client, "admin@example.com")
    await _promote_to_admin(db_session, "admin@example.com")
    resp = await client.post(
        "/auth/login",
        json={"email": "admin@example.com", "password": "password123"},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


async def _create_category_and_product(
    client: AsyncClient,
    admin_token: str,
    price: str = "25.00",
    is_active: bool = True,
) -> dict:
    cat_resp = await client.post(
        "/categories",
        json={"name": "Test Category"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert cat_resp.status_code == 201
    cat = cat_resp.json()

    prod_resp = await client.post(
        "/products",
        json={
            "name": "Test Product",
            "description": "A product for cart testing",
            "price": price,
            "category_id": cat["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert prod_resp.status_code == 201
    return prod_resp.json()


# ---------------------------------------------------------------------------
# GET /cart
# ---------------------------------------------------------------------------


async def test_get_cart_unauthenticated(client: AsyncClient):
    """Unauthenticated GET /cart returns 401."""
    resp = await client.get("/cart")
    assert resp.status_code == 401


async def test_get_cart_empty_on_first_access(client: AsyncClient):
    """GET /cart creates an empty cart if none exists."""
    token = await _register_user(client)
    resp = await client.get("/cart", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["item_count"] == 0
    assert Decimal(data["total"]) == Decimal("0.00")


# ---------------------------------------------------------------------------
# POST /cart/items
# ---------------------------------------------------------------------------


async def test_add_item_to_cart(client: AsyncClient, db_session):
    """Adding a product to cart creates a cart item."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token, price="15.00")

    token = await _register_user(client, "buyer@example.com")
    resp = await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 2},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["item_count"] == 1
    assert data["items"][0]["product_id"] == product["id"]
    assert data["items"][0]["quantity"] == 2
    assert Decimal(data["items"][0]["subtotal"]) == Decimal("30.00")
    assert Decimal(data["total"]) == Decimal("30.00")


async def test_add_same_product_twice_updates_quantity(client: AsyncClient, db_session):
    """Adding the same product twice increments quantity."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token, price="10.00")

    token = await _register_user(client, "buyer2@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 1},
        headers=headers,
    )
    resp = await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 3},
        headers=headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["item_count"] == 1
    assert data["items"][0]["quantity"] == 4  # 1 + 3
    assert Decimal(data["total"]) == Decimal("40.00")


async def test_add_nonexistent_product(client: AsyncClient):
    """Adding a non-existent product returns 404."""
    token = await _register_user(client)
    resp = await client.post(
        "/cart/items",
        json={"product_id": 9999, "quantity": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


async def test_add_inactive_product(client: AsyncClient, db_session):
    """Adding an inactive product returns 400."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token)

    # Deactivate product
    await client.put(
        f"/products/{product['id']}",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    token = await _register_user(client, "buyer3@example.com")
    resp = await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400


async def test_add_item_zero_quantity_rejected(client: AsyncClient):
    """quantity=0 is rejected with 422."""
    token = await _register_user(client)
    resp = await client.post(
        "/cart/items",
        json={"product_id": 1, "quantity": 0},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422


async def test_add_item_requires_auth(client: AsyncClient):
    """POST /cart/items without auth returns 401."""
    resp = await client.post("/cart/items", json={"product_id": 1, "quantity": 1})
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# PUT /cart/items/{item_id}
# ---------------------------------------------------------------------------


async def test_update_cart_item_quantity(client: AsyncClient, db_session):
    """PUT /cart/items/{id} updates quantity."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token, price="20.00")

    token = await _register_user(client, "buyer4@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    add_resp = await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 1},
        headers=headers,
    )
    item_id = add_resp.json()["items"][0]["id"]

    resp = await client.put(
        f"/cart/items/{item_id}",
        json={"quantity": 5},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"][0]["quantity"] == 5
    assert Decimal(data["total"]) == Decimal("100.00")


async def test_update_cart_item_zero_quantity_rejected(client: AsyncClient, db_session):
    """quantity=0 on update returns 422."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token)

    token = await _register_user(client, "buyer5@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    add_resp = await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 2},
        headers=headers,
    )
    item_id = add_resp.json()["items"][0]["id"]

    resp = await client.put(
        f"/cart/items/{item_id}",
        json={"quantity": 0},
        headers=headers,
    )
    assert resp.status_code == 422


async def test_update_cart_item_wrong_user(client: AsyncClient, db_session):
    """User cannot update another user's cart item."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token)

    owner_token = await _register_user(client, "owner@example.com")
    other_token = await _register_user(client, "other@example.com")

    add_resp = await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 1},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    item_id = add_resp.json()["items"][0]["id"]

    resp = await client.put(
        f"/cart/items/{item_id}",
        json={"quantity": 5},
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code in (403, 404)


# ---------------------------------------------------------------------------
# DELETE /cart/items/{item_id}
# ---------------------------------------------------------------------------


async def test_remove_cart_item(client: AsyncClient, db_session):
    """DELETE /cart/items/{id} removes the item from the cart."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token)

    token = await _register_user(client, "buyer6@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    add_resp = await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 2},
        headers=headers,
    )
    item_id = add_resp.json()["items"][0]["id"]

    resp = await client.delete(f"/cart/items/{item_id}", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["item_count"] == 0
    assert Decimal(data["total"]) == Decimal("0.00")


async def test_remove_nonexistent_cart_item(client: AsyncClient):
    """DELETE /cart/items/9999 returns 404."""
    token = await _register_user(client)
    resp = await client.delete(
        "/cart/items/9999",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /cart
# ---------------------------------------------------------------------------


async def test_clear_cart(client: AsyncClient, db_session):
    """DELETE /cart removes all items."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token)

    token = await _register_user(client, "buyer7@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 3},
        headers=headers,
    )

    resp = await client.delete("/cart", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["item_count"] == 0
    assert data["items"] == []


async def test_clear_cart_requires_auth(client: AsyncClient):
    """DELETE /cart without auth returns 401."""
    resp = await client.delete("/cart")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Cart isolation between users
# ---------------------------------------------------------------------------


async def test_carts_are_isolated_per_user(client: AsyncClient, db_session):
    """Two users each have their own separate cart."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _create_category_and_product(client, admin_token, price="10.00")

    token_a = await _register_user(client, "usera@example.com")
    token_b = await _register_user(client, "userb@example.com")

    await client.post(
        "/cart/items",
        json={"product_id": product["id"], "quantity": 5},
        headers={"Authorization": f"Bearer {token_a}"},
    )

    # User B's cart should be empty
    resp_b = await client.get("/cart", headers={"Authorization": f"Bearer {token_b}"})
    assert resp_b.status_code == 200
    assert resp_b.json()["item_count"] == 0
