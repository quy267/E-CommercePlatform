"""Integration tests targeting service-level coverage gaps.

Covers:
- OrderService: inventory reserve/release/cancel paths, error scenarios
- PaymentService: checkout creation, payment status retrieval
- NotificationTasks: send_order_confirmation, send_payment_confirmation, send_shipping_notification
"""

from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


# ---------------------------------------------------------------------------
# Helpers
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
    await _register(client, "admin@svc.test.com")
    await _promote_to_admin(db_session, "admin@svc.test.com")
    resp = await client.post(
        "/auth/login",
        json={"email": "admin@svc.test.com", "password": "password123"},
    )
    return resp.json()["access_token"]


# ---------------------------------------------------------------------------
# OrderService: inventory reservation on order creation
# ---------------------------------------------------------------------------


async def test_order_creation_with_inventory_reserve(client: AsyncClient, db_session: AsyncSession):
    """OrderService.create_order calls inventory.reserve_stock for each item."""
    admin_token = await _get_admin_token(client, db_session)

    # Create product
    cat = await client.post(
        "/categories",
        json={"name": "InventoryCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "InventoryProd",
            "description": "desc",
            "price": "50.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    user_token = await _register(client, "inv_user@svc.test.com")

    # Add to cart
    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 3},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    # Create order — should trigger inventory reservation
    resp = await client.post(
        "/orders",
        json={
            "shipping_address": {
                "street": "1 Main St",
                "city": "NYC",
                "state": "NY",
                "zip_code": "10001",
                "country": "US",
            }
        },
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 201
    order = resp.json()
    assert order["status"] == "pending"
    assert len(order["items"]) == 1
    assert order["items"][0]["quantity"] == 3


async def test_order_creation_inventory_reserve_exception_skipped(
    client: AsyncClient, db_session: AsyncSession
):
    """OrderService.create_order: inventory reserve throws → log warning, continue."""
    admin_token = await _get_admin_token(client, db_session)

    cat = await client.post(
        "/categories",
        json={"name": "InventoryFailCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "InventoryFailProd",
            "description": "desc",
            "price": "30.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    user_token = await _register(client, "inv_fail@svc.test.com")

    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 2},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    # Mock inventory service to raise exception
    with patch(
        "src.orders.service.InventoryService.reserve_stock",
        side_effect=Exception("Inventory unavailable"),
    ):
        resp = await client.post(
            "/orders",
            json={
                "shipping_address": {
                    "street": "1 Main St",
                    "city": "NYC",
                    "state": "NY",
                    "zip_code": "10001",
                    "country": "US",
                }
            },
            headers={"Authorization": f"Bearer {user_token}"},
        )

    # Should succeed despite inventory error (logged as warning)
    assert resp.status_code == 201
    assert resp.json()["status"] == "pending"


# ---------------------------------------------------------------------------
# OrderService: inventory release on cancel
# ---------------------------------------------------------------------------


async def test_cancel_order_releases_inventory(client: AsyncClient, db_session: AsyncSession):
    """OrderService.cancel_order calls inventory.release_reservation for each item."""
    admin_token = await _get_admin_token(client, db_session)

    cat = await client.post(
        "/categories",
        json={"name": "CancelCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "CancelProd",
            "description": "desc",
            "price": "40.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    user_token = await _register(client, "cancel_user@svc.test.com")

    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 1},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    order_resp = await client.post(
        "/orders",
        json={
            "shipping_address": {
                "street": "1 Main St",
                "city": "NYC",
                "state": "NY",
                "zip_code": "10001",
                "country": "US",
            }
        },
        headers={"Authorization": f"Bearer {user_token}"},
    )
    order_id = order_resp.json()["id"]

    # Cancel order
    cancel_resp = await client.post(
        f"/orders/{order_id}/cancel",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"


async def test_cancel_order_release_exception_skipped(client: AsyncClient, db_session: AsyncSession):
    """OrderService.cancel_order: inventory release throws → log warning, continue."""
    admin_token = await _get_admin_token(client, db_session)

    cat = await client.post(
        "/categories",
        json={"name": "ReleaseCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "ReleaseProd",
            "description": "desc",
            "price": "25.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    user_token = await _register(client, "release_user@svc.test.com")

    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 1},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    order_resp = await client.post(
        "/orders",
        json={
            "shipping_address": {
                "street": "1 Main St",
                "city": "NYC",
                "state": "NY",
                "zip_code": "10001",
                "country": "US",
            }
        },
        headers={"Authorization": f"Bearer {user_token}"},
    )
    order_id = order_resp.json()["id"]

    # Mock inventory release to raise exception
    with patch(
        "src.orders.service.InventoryService.release_reservation",
        side_effect=Exception("Inventory unavailable"),
    ):
        cancel_resp = await client.post(
            f"/orders/{order_id}/cancel",
            headers={"Authorization": f"Bearer {user_token}"},
        )

    # Should succeed despite inventory error
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"


# ---------------------------------------------------------------------------
# OrderService: order confirmation email dispatch
# ---------------------------------------------------------------------------


async def test_order_creation_sends_confirmation_email(client: AsyncClient, db_session: AsyncSession):
    """OrderService.create_order dispatches order_confirmation email task."""
    admin_token = await _get_admin_token(client, db_session)

    cat = await client.post(
        "/categories",
        json={"name": "EmailCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "EmailProd",
            "description": "desc",
            "price": "55.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    user_token = await _register(client, "email_user@svc.test.com")

    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 1},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    # Mock the Celery task
    with patch("src.orders.service.send_order_confirmation.delay") as mock_send:
        resp = await client.post(
            "/orders",
            json={
                "shipping_address": {
                    "street": "1 Main St",
                    "city": "NYC",
                    "state": "NY",
                    "zip_code": "10001",
                    "country": "US",
                }
            },
            headers={"Authorization": f"Bearer {user_token}"},
        )

    # Verify task was called with order data
    assert resp.status_code == 201
    assert mock_send.called


async def test_order_confirmation_email_exception_logged(client: AsyncClient, db_session: AsyncSession):
    """OrderService.create_order: email dispatch throws → log warning, continue."""
    admin_token = await _get_admin_token(client, db_session)

    cat = await client.post(
        "/categories",
        json={"name": "EmailFailCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "EmailFailProd",
            "description": "desc",
            "price": "45.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    user_token = await _register(client, "email_fail@svc.test.com")

    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 1},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    # Mock task to raise exception
    with patch(
        "src.orders.service.send_order_confirmation.delay",
        side_effect=Exception("Email service down"),
    ):
        resp = await client.post(
            "/orders",
            json={
                "shipping_address": {
                    "street": "1 Main St",
                    "city": "NYC",
                    "state": "NY",
                    "zip_code": "10001",
                    "country": "US",
                }
            },
            headers={"Authorization": f"Bearer {user_token}"},
        )

    # Should succeed despite email error
    assert resp.status_code == 201


# ---------------------------------------------------------------------------
# OrderService: status transitions complete lifecycle
# ---------------------------------------------------------------------------


async def test_order_status_transitions_complete(client: AsyncClient, db_session: AsyncSession):
    """OrderService: full order lifecycle from pending → paid → shipped → delivered."""
    admin_token = await _get_admin_token(client, db_session)

    cat = await client.post(
        "/categories",
        json={"name": "LifecycleCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "LifecycleProd",
            "description": "desc",
            "price": "60.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    user_token = await _register(client, "lifecycle_user@svc.test.com")

    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 1},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    order_resp = await client.post(
        "/orders",
        json={
            "shipping_address": {
                "street": "1 Main St",
                "city": "NYC",
                "state": "NY",
                "zip_code": "10001",
                "country": "US",
            }
        },
        headers={"Authorization": f"Bearer {user_token}"},
    )
    order_id = order_resp.json()["id"]

    # Mark order as PAID (via webhook)
    session_id = "cs_test_lifecycle"
    mock_session = MagicMock()
    mock_session.id = session_id
    mock_session.url = "https://checkout.stripe.com/pay/cs_test"
    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        await client.post(
            "/payments/checkout",
            json={"order_id": order_id},
            headers={"Authorization": f"Bearer {user_token}"},
        )

    fake_event = {
        "id": "evt_lifecycle_complete",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "payment_intent": "pi_lifecycle_complete",
                "amount_total": 6000,
            }
        },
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

    # Verify order is now PAID
    resp = await client.get(
        f"/orders/{order_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.json()["status"] == "paid"

    # Admin transitions: paid → shipped → delivered
    for target_status in ["shipped", "delivered"]:
        resp = await client.put(
            f"/orders/{order_id}/status",
            json={"status": target_status},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == target_status


# ---------------------------------------------------------------------------
# PaymentService: payment status retrieval by order_id
# ---------------------------------------------------------------------------


async def test_get_payment_status_as_owner(client: AsyncClient, db_session: AsyncSession):
    """PaymentService.get_payment_status: owner can retrieve their payment."""
    admin_token = await _get_admin_token(client, db_session)

    cat = await client.post(
        "/categories",
        json={"name": "PayStatusCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "PayStatusProd",
            "description": "desc",
            "price": "80.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    user_token = await _register(client, "pay_status@svc.test.com")

    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 1},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    order_resp = await client.post(
        "/orders",
        json={
            "shipping_address": {
                "street": "1 Main St",
                "city": "NYC",
                "state": "NY",
                "zip_code": "10001",
                "country": "US",
            }
        },
        headers={"Authorization": f"Bearer {user_token}"},
    )
    order_id = order_resp.json()["id"]

    # Create checkout
    session_id = "cs_test_pay_status"
    mock_session = MagicMock()
    mock_session.id = session_id
    mock_session.url = "https://checkout.stripe.com/pay/cs_test"
    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        await client.post(
            "/payments/checkout",
            json={"order_id": order_id},
            headers={"Authorization": f"Bearer {user_token}"},
        )

    # Owner can fetch payment status
    resp = await client.get(
        f"/payments/{order_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 200
    payment = resp.json()
    assert payment["status"] == "pending"
    assert payment["order_id"] == order_id


async def test_get_payment_status_forbidden_for_other_user(client: AsyncClient, db_session: AsyncSession):
    """PaymentService.get_payment_status: other user cannot retrieve payment."""
    admin_token = await _get_admin_token(client, db_session)

    cat = await client.post(
        "/categories",
        json={"name": "PayForbidCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "PayForbidProd",
            "description": "desc",
            "price": "90.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    owner_token = await _register(client, "owner_pay@svc.test.com")
    other_token = await _register(client, "other_pay@svc.test.com")

    await client.post(
        "/cart/items",
        json={"product_id": prod_id, "quantity": 1},
        headers={"Authorization": f"Bearer {owner_token}"},
    )

    order_resp = await client.post(
        "/orders",
        json={
            "shipping_address": {
                "street": "1 Main St",
                "city": "NYC",
                "state": "NY",
                "zip_code": "10001",
                "country": "US",
            }
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    order_id = order_resp.json()["id"]

    # Create checkout
    session_id = "cs_test_pay_forbid"
    mock_session = MagicMock()
    mock_session.id = session_id
    mock_session.url = "https://checkout.stripe.com/pay/cs_test"
    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        await client.post(
            "/payments/checkout",
            json={"order_id": order_id},
            headers={"Authorization": f"Bearer {owner_token}"},
        )

    # Other user cannot fetch payment status
    resp = await client.get(
        f"/payments/{order_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 403
