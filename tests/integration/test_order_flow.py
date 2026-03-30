"""Integration tests for order endpoints."""

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

SHIPPING = {
    "street": "123 Main St",
    "city": "New York",
    "state": "NY",
    "zip_code": "10001",
    "country": "US",
}


async def _register(client: AsyncClient, email: str) -> str:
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
    await _register(client, "admin@example.com")
    await _promote_to_admin(db_session, "admin@example.com")
    resp = await client.post(
        "/auth/login",
        json={"email": "admin@example.com", "password": "password123"},
    )
    return resp.json()["access_token"]


async def _setup_product(
    client: AsyncClient, admin_token: str, price: str = "20.00", name: str = "Item"
) -> dict:
    cat = await client.post(
        "/categories",
        json={"name": f"Cat-{name}"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert cat.status_code == 201
    prod = await client.post(
        "/products",
        json={
            "name": name,
            "description": "desc",
            "price": price,
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert prod.status_code == 201
    return prod.json()


async def _add_to_cart(client: AsyncClient, token: str, product_id: int, qty: int) -> None:
    resp = await client.post(
        "/cart/items",
        json={"product_id": product_id, "quantity": qty},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201, resp.text


async def _create_order(client: AsyncClient, token: str) -> dict:
    resp = await client.post(
        "/orders",
        json={"shipping_address": SHIPPING},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# POST /orders
# ---------------------------------------------------------------------------


async def test_create_order_from_cart(client: AsyncClient, db_session):
    """Full flow: add to cart → create order → verify snapshot + cart cleared."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="25.00", name="Widget")

    token = await _register(client, "buyer@example.com")
    await _add_to_cart(client, token, product["id"], qty=3)

    order = await _create_order(client, token)

    assert order["status"] == "pending"
    assert Decimal(order["total_amount"]) == Decimal("75.00")  # 3 * 25.00
    assert len(order["items"]) == 1
    assert order["items"][0]["quantity"] == 3
    assert Decimal(order["items"][0]["unit_price"]) == Decimal("25.00")
    assert Decimal(order["items"][0]["subtotal"]) == Decimal("75.00")

    # Cart must be empty after order
    cart_resp = await client.get("/cart", headers={"Authorization": f"Bearer {token}"})
    assert cart_resp.json()["item_count"] == 0


async def test_create_order_empty_cart(client: AsyncClient):
    """POST /orders with empty cart returns 400."""
    token = await _register(client, "empty@example.com")
    resp = await client.post(
        "/orders",
        json={"shipping_address": SHIPPING},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400


async def test_create_order_requires_auth(client: AsyncClient):
    """POST /orders without auth returns 401."""
    resp = await client.post("/orders", json={"shipping_address": SHIPPING})
    assert resp.status_code == 401


async def test_price_snapshot_unchanged_after_product_update(client: AsyncClient, db_session):
    """Changing product price after order does not affect existing order items."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="50.00", name="Gadget")

    token = await _register(client, "snapshot@example.com")
    await _add_to_cart(client, token, product["id"], qty=1)
    order = await _create_order(client, token)

    # Change product price
    await client.put(
        f"/products/{product['id']}",
        json={"price": "99.99"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    # Fetch order and verify price unchanged
    resp = await client.get(
        f"/orders/{order['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert Decimal(resp.json()["items"][0]["unit_price"]) == Decimal("50.00")


async def test_order_total_is_server_computed(client: AsyncClient, db_session):
    """Total equals SUM(unit_price * quantity) for multiple items."""
    admin_token = await _get_admin_token(client, db_session)
    prod_a = await _setup_product(client, admin_token, price="10.00", name="Alpha")
    prod_b = await _setup_product(client, admin_token, price="30.00", name="Beta")

    token = await _register(client, "multi@example.com")
    await _add_to_cart(client, token, prod_a["id"], qty=2)
    await _add_to_cart(client, token, prod_b["id"], qty=1)

    order = await _create_order(client, token)
    assert Decimal(order["total_amount"]) == Decimal("50.00")  # 2*10 + 1*30


# ---------------------------------------------------------------------------
# GET /orders
# ---------------------------------------------------------------------------


async def test_list_orders_customer_sees_own(client: AsyncClient, db_session):
    """Customer sees only their own orders."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod1")

    token_a = await _register(client, "a@example.com")
    token_b = await _register(client, "b@example.com")

    await _add_to_cart(client, token_a, product["id"], qty=1)
    await _create_order(client, token_a)

    resp = await client.get("/orders", headers={"Authorization": f"Bearer {token_b}"})
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


async def test_list_orders_admin_sees_all(client: AsyncClient, db_session):
    """Admin sees all orders across users."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod2")

    token_c = await _register(client, "c@example.com")
    await _add_to_cart(client, token_c, product["id"], qty=1)
    await _create_order(client, token_c)

    resp = await client.get("/orders", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1


# ---------------------------------------------------------------------------
# GET /orders/{id}
# ---------------------------------------------------------------------------


async def test_get_order_detail_owner(client: AsyncClient, db_session):
    """Owner can fetch their order detail."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="15.00", name="Prod3")

    token = await _register(client, "detail@example.com")
    await _add_to_cart(client, token, product["id"], qty=2)
    order = await _create_order(client, token)

    resp = await client.get(
        f"/orders/{order['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == order["id"]
    assert data["shipping_address"]["city"] == "New York"


async def test_get_order_detail_forbidden_for_other_user(client: AsyncClient, db_session):
    """Another user cannot view someone else's order."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod4")

    owner_token = await _register(client, "owner@example.com")
    other_token = await _register(client, "other@example.com")

    await _add_to_cart(client, owner_token, product["id"], qty=1)
    order = await _create_order(client, owner_token)

    resp = await client.get(
        f"/orders/{order['id']}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 403


async def test_get_order_not_found(client: AsyncClient):
    """GET /orders/9999 returns 404."""
    token = await _register(client, "nobody@example.com")
    resp = await client.get("/orders/9999", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# PUT /orders/{id}/status (admin)
# ---------------------------------------------------------------------------


async def test_admin_update_status_pending_to_paid_blocked(client: AsyncClient, db_session):
    """Admin cannot directly move order from pending to paid (must come from webhook)."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod5")

    token = await _register(client, "pay@example.com")
    await _add_to_cart(client, token, product["id"], qty=1)
    order = await _create_order(client, token)

    resp = await client.put(
        f"/orders/{order['id']}/status",
        json={"status": "paid"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 400
    assert "payment webhook" in resp.json()["detail"].lower()


async def test_admin_full_status_chain(client: AsyncClient, db_session):
    """Full status chain: webhook marks paid, admin then ships and delivers."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod6")

    token = await _register(client, "chain@example.com")
    await _add_to_cart(client, token, product["id"], qty=1)
    order = await _create_order(client, token)
    order_id = order["id"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Mark order PAID via payment flow (webhook)
    session_id = "cs_test_chain_001"
    mock_session = MagicMock()
    mock_session.id = session_id
    mock_session.url = "https://checkout.stripe.com/pay/cs_test_chain_001"
    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        await client.post(
            "/payments/checkout",
            json={"order_id": order_id},
            headers={"Authorization": f"Bearer {token}"},
        )

    fake_event = {
        "id": "evt_chain_001",
        "type": "checkout.session.completed",
        "data": {"object": {"id": session_id, "payment_intent": "pi_chain_001"}},
    }
    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Verify order is paid
    resp = await client.get(f"/orders/{order_id}", headers=headers)
    assert resp.json()["status"] == "paid"

    # Admin transitions: paid → shipped → delivered
    for target_status in ["shipped", "delivered"]:
        resp = await client.put(
            f"/orders/{order_id}/status",
            json={"status": target_status},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == target_status


async def test_admin_invalid_status_transition(client: AsyncClient, db_session):
    """pending → shipped is rejected with 400 (must go through paid first)."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod7")

    token = await _register(client, "badtrans@example.com")
    await _add_to_cart(client, token, product["id"], qty=1)
    order = await _create_order(client, token)
    order_id = order["id"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Try to skip from pending → shipped (invalid — must go pending→paid first)
    resp = await client.put(
        f"/orders/{order_id}/status",
        json={"status": "shipped"},
        headers=headers,
    )
    assert resp.status_code == 400


async def test_update_status_requires_admin(client: AsyncClient, db_session):
    """Customer cannot update order status."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod8")

    token = await _register(client, "cust@example.com")
    await _add_to_cart(client, token, product["id"], qty=1)
    order = await _create_order(client, token)

    resp = await client.put(
        f"/orders/{order['id']}/status",
        json={"status": "paid"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# POST /orders/{id}/cancel
# ---------------------------------------------------------------------------


async def test_customer_cancel_pending_order(client: AsyncClient, db_session):
    """Customer can cancel their own pending order."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod9")

    token = await _register(client, "cancel@example.com")
    await _add_to_cart(client, token, product["id"], qty=1)
    order = await _create_order(client, token)

    resp = await client.post(
        f"/orders/{order['id']}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


async def test_customer_cannot_cancel_paid_order(client: AsyncClient, db_session):
    """Customer cannot cancel after payment (order is PAID via webhook)."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod10")

    token = await _register(client, "ncancel@example.com")
    await _add_to_cart(client, token, product["id"], qty=1)
    order = await _create_order(client, token)
    order_id = order["id"]

    # Mark order as PAID via payment webhook flow
    session_id = "cs_test_ncancel_001"
    mock_session = MagicMock()
    mock_session.id = session_id
    mock_session.url = "https://checkout.stripe.com/pay/cs_test_ncancel_001"
    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        await client.post(
            "/payments/checkout",
            json={"order_id": order_id},
            headers={"Authorization": f"Bearer {token}"},
        )

    fake_event = {
        "id": "evt_ncancel_001",
        "type": "checkout.session.completed",
        "data": {"object": {"id": session_id, "payment_intent": "pi_ncancel_001"}},
    }
    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Verify order is paid
    paid_resp = await client.get(f"/orders/{order_id}", headers={"Authorization": f"Bearer {token}"})
    assert paid_resp.json()["status"] == "paid"

    # Customer cannot cancel a paid order
    resp = await client.post(
        f"/orders/{order_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 400


async def test_customer_cannot_cancel_other_users_order(client: AsyncClient, db_session):
    """Customer cannot cancel another user's order."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="10.00", name="Prod11")

    owner_token = await _register(client, "ord_owner@example.com")
    other_token = await _register(client, "ord_other@example.com")

    await _add_to_cart(client, owner_token, product["id"], qty=1)
    order = await _create_order(client, owner_token)

    resp = await client.post(
        f"/orders/{order['id']}/cancel",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 403
