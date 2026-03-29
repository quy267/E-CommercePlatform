"""E2E test: full customer purchase journey.

Flow: register → login → admin creates product → add to cart →
      create order → mock checkout → simulate webhook → verify paid →
      admin ships → customer submits review.
"""

import uuid
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient

SHIPPING = {
    "street": "1 Commerce St",
    "city": "San Francisco",
    "state": "CA",
    "zip_code": "94105",
    "country": "US",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _register(client: AsyncClient, email: str, full_name: str = "Test User") -> str:
    resp = await client.post(
        "/auth/register",
        json={"email": email, "password": "Secret123!", "full_name": full_name},
    )
    assert resp.status_code == 201, f"register failed: {resp.text}"
    return resp.json()["access_token"]


async def _login(client: AsyncClient, email: str) -> str:
    resp = await client.post(
        "/auth/login",
        json={"email": email, "password": "Secret123!"},
    )
    assert resp.status_code == 200, f"login failed: {resp.text}"
    return resp.json()["access_token"]


async def _promote_to_admin(db_session, email: str) -> None:
    from sqlalchemy import update

    from src.auth.models import User, UserRole

    stmt = update(User).where(User.email == email).values(role=UserRole.ADMIN)
    await db_session.execute(stmt)
    await db_session.flush()


async def _get_admin_token(client: AsyncClient, db_session) -> str:
    email = f"admin-e2e-{uuid.uuid4().hex[:6]}@example.com"
    await _register(client, email, full_name="Admin User")
    await _promote_to_admin(db_session, email)
    return await _login(client, email)


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _mock_stripe_session(session_id: str, url: str = "https://checkout.stripe.com/pay/test") -> MagicMock:
    session = MagicMock()
    session.id = session_id
    session.url = url
    return session


# ---------------------------------------------------------------------------
# Full purchase flow
# ---------------------------------------------------------------------------


async def test_full_purchase_flow(client: AsyncClient, db_session):
    """End-to-end: register → add to cart → order → pay → ship → review."""

    # ------------------------------------------------------------------ #
    # 1. Admin creates product                                             #
    # ------------------------------------------------------------------ #
    admin_token = await _get_admin_token(client, db_session)

    cat_resp = await client.post(
        "/categories",
        json={"name": f"Electronics-{uuid.uuid4().hex[:6]}"},
        headers=_auth(admin_token),
    )
    assert cat_resp.status_code == 201, cat_resp.text
    category_id = cat_resp.json()["id"]

    prod_resp = await client.post(
        "/products",
        json={
            "name": "Premium Widget",
            "description": "A high-quality widget for testing",
            "price": "49.99",
            "category_id": category_id,
        },
        headers=_auth(admin_token),
    )
    assert prod_resp.status_code == 201, prod_resp.text
    product_id = prod_resp.json()["id"]

    # ------------------------------------------------------------------ #
    # 2. Customer registers and logs in                                    #
    # ------------------------------------------------------------------ #
    customer_email = f"customer-e2e-{uuid.uuid4().hex[:6]}@example.com"
    customer_token = await _register(client, customer_email, full_name="Jane Buyer")

    # ------------------------------------------------------------------ #
    # 3. Browse products                                                   #
    # ------------------------------------------------------------------ #
    browse_resp = await client.get("/products", headers=_auth(customer_token))
    assert browse_resp.status_code == 200
    items = browse_resp.json()["items"]
    assert any(p["id"] == product_id for p in items)

    # ------------------------------------------------------------------ #
    # 4. Add item to cart                                                  #
    # ------------------------------------------------------------------ #
    cart_resp = await client.post(
        "/cart/items",
        json={"product_id": product_id, "quantity": 2},
        headers=_auth(customer_token),
    )
    assert cart_resp.status_code == 201, cart_resp.text

    # Verify cart shows item (item_count = distinct line items, not total quantity)
    cart_view = await client.get("/cart", headers=_auth(customer_token))
    assert cart_view.status_code == 200
    assert cart_view.json()["item_count"] == 1
    assert cart_view.json()["items"][0]["quantity"] == 2

    # ------------------------------------------------------------------ #
    # 5. Create order from cart                                            #
    # ------------------------------------------------------------------ #
    order_resp = await client.post(
        "/orders",
        json={"shipping_address": SHIPPING},
        headers=_auth(customer_token),
    )
    assert order_resp.status_code == 201, order_resp.text
    order = order_resp.json()
    order_id = order["id"]

    assert order["status"] == "pending"
    assert Decimal(order["total_amount"]) == Decimal("99.98")  # 2 × 49.99
    assert len(order["items"]) == 1
    assert order["items"][0]["quantity"] == 2

    # Cart should be empty after order
    cart_after = await client.get("/cart", headers=_auth(customer_token))
    assert cart_after.json()["item_count"] == 0

    # ------------------------------------------------------------------ #
    # 6. Create Stripe checkout session                                    #
    # ------------------------------------------------------------------ #
    session_id = f"cs_test_{uuid.uuid4().hex[:16]}"
    mock_session = _mock_stripe_session(session_id)

    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        checkout_resp = await client.post(
            "/payments/checkout",
            json={"order_id": order_id},
            headers=_auth(customer_token),
        )
    assert checkout_resp.status_code == 200, checkout_resp.text
    assert "checkout_url" in checkout_resp.json()

    # ------------------------------------------------------------------ #
    # 7. Simulate Stripe webhook: checkout.session.completed              #
    # ------------------------------------------------------------------ #
    fake_event = {
        "id": f"evt_{uuid.uuid4().hex[:16]}",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "payment_intent": f"pi_{uuid.uuid4().hex[:16]}",
            }
        },
    }

    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"mock": "payload"}',
            headers={"stripe-signature": "t=123,v1=mocksig"},
        )
    assert webhook_resp.status_code == 200, webhook_resp.text

    # ------------------------------------------------------------------ #
    # 8. Verify order is now paid                                          #
    # ------------------------------------------------------------------ #
    paid_order_resp = await client.get(
        f"/orders/{order_id}",
        headers=_auth(customer_token),
    )
    assert paid_order_resp.status_code == 200
    assert paid_order_resp.json()["status"] == "paid"

    # ------------------------------------------------------------------ #
    # 9. Admin marks order as shipped then delivered                       #
    # ------------------------------------------------------------------ #
    shipped_resp = await client.put(
        f"/orders/{order_id}/status",
        json={"status": "shipped"},
        headers=_auth(admin_token),
    )
    assert shipped_resp.status_code == 200, shipped_resp.text
    assert shipped_resp.json()["status"] == "shipped"

    delivered_resp = await client.put(
        f"/orders/{order_id}/status",
        json={"status": "delivered"},
        headers=_auth(admin_token),
    )
    assert delivered_resp.status_code == 200, delivered_resp.text
    assert delivered_resp.json()["status"] == "delivered"

    # ------------------------------------------------------------------ #
    # 10. Customer submits a review                                        #
    # ------------------------------------------------------------------ #
    review_resp = await client.post(
        f"/products/{product_id}/reviews",
        json={"rating": 5, "title": "Excellent!", "content": "Best widget ever."},
        headers=_auth(customer_token),
    )
    assert review_resp.status_code == 201, review_resp.text
    review = review_resp.json()
    assert review["rating"] == 5
    assert review["title"] == "Excellent!"
    review_id = review["id"]

    # Admin approves the review so it appears in the public listing
    approve_resp = await client.put(
        f"/reviews/{review_id}/approve",
        headers=_auth(admin_token),
    )
    assert approve_resp.status_code == 200, approve_resp.text

    # Approved review is visible on product
    reviews_resp = await client.get(f"/products/{product_id}/reviews")
    assert reviews_resp.status_code == 200
    assert reviews_resp.json()["total"] >= 1


# ---------------------------------------------------------------------------
# Purchase flow — unhappy paths
# ---------------------------------------------------------------------------


async def test_cannot_order_with_empty_cart(client: AsyncClient):
    """Ordering with no cart items returns 400."""
    token = await _register(client, f"empty-{uuid.uuid4().hex[:6]}@example.com")
    resp = await client.post(
        "/orders",
        json={"shipping_address": SHIPPING},
        headers=_auth(token),
    )
    assert resp.status_code == 400


async def test_unauthenticated_cannot_add_to_cart(client: AsyncClient):
    """Adding to cart without auth returns 401."""
    resp = await client.post("/cart/items", json={"product_id": 1, "quantity": 1})
    assert resp.status_code == 401


async def test_unauthenticated_cannot_create_order(client: AsyncClient):
    """Creating order without auth returns 401."""
    resp = await client.post("/orders", json={"shipping_address": SHIPPING})
    assert resp.status_code == 401


async def test_customer_cannot_create_product(client: AsyncClient):
    """Regular customer cannot create a product (admin-only)."""
    token = await _register(client, f"nonadmin-{uuid.uuid4().hex[:6]}@example.com")
    resp = await client.post(
        "/products",
        json={
            "name": "Hack Product",
            "description": "desc",
            "price": "1.00",
            "category_id": 1,
        },
        headers=_auth(token),
    )
    assert resp.status_code == 403
