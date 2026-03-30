"""Integration tests for webhook handlers — targeting high-coverage gaps in webhook_handlers.py.

These tests exercise:
- checkout.session.completed: amount mismatch, no payment found, inventory confirm
- checkout.session.expired: no payment found, inventory release
- charge.refunded: no payment intent, no payment found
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
    await _register(client, "admin@webhook.test.com")
    await _promote_to_admin(db_session, "admin@webhook.test.com")
    resp = await client.post(
        "/auth/login",
        json={"email": "admin@webhook.test.com", "password": "password123"},
    )
    return resp.json()["access_token"]


async def _setup_product(client: AsyncClient, admin_token: str, price: str = "100.00") -> dict:
    cat = await client.post(
        "/categories",
        json={"name": f"WebhookCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert cat.status_code == 201
    prod = await client.post(
        "/products",
        json={
            "name": "WebhookProd",
            "description": "desc",
            "price": price,
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert prod.status_code == 201
    return prod.json()


async def _create_order_for_webhook(
    client: AsyncClient, admin_token: str, user_token: str, product_id: int, qty: int = 1
) -> dict:
    """Create order and return dict with order_id."""
    await client.post(
        "/cart/items",
        json={"product_id": product_id, "quantity": qty},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    resp = await client.post(
        "/orders",
        json={
            "shipping_address": {
                "street": "123 Main St",
                "city": "NYC",
                "state": "NY",
                "zip_code": "10001",
                "country": "US",
            }
        },
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# checkout.session.completed — Amount mismatch scenario
# ---------------------------------------------------------------------------


async def test_webhook_checkout_completed_amount_mismatch(client: AsyncClient, db_session: AsyncSession):
    """checkout.session.completed with Stripe amount != local amount → payment marked FAILED."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="50.00")

    user_token = await _register(client, "amt_mismatch@test.com")
    order = await _create_order_for_webhook(client, admin_token, user_token, product["id"], qty=1)
    order_id = order["id"]

    # Create checkout session
    session_id = "cs_test_amt_mismatch"
    mock_session = MagicMock()
    mock_session.id = session_id
    mock_session.url = "https://checkout.stripe.com/pay/cs_test"
    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        resp = await client.post(
            "/payments/checkout",
            json={"order_id": order_id},
            headers={"Authorization": f"Bearer {user_token}"},
        )
    assert resp.status_code == 200

    # Simulate webhook with MISMATCHED amount (order is 5000 cents, webhook says 9999 cents)
    fake_event = {
        "id": "evt_amt_mismatch_001",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "payment_intent": "pi_amt_mismatch_001",
                "amount_total": 9999,  # Mismatch: should be 5000 (50.00 * 100)
            }
        },
    }

    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    assert webhook_resp.status_code == 200

    # Verify payment status is FAILED (not COMPLETED)
    pay_resp = await client.get(
        f"/payments/{order_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert pay_resp.status_code == 200
    assert pay_resp.json()["status"] == "failed"


# ---------------------------------------------------------------------------
# checkout.session.completed — Payment not found
# ---------------------------------------------------------------------------


async def test_webhook_checkout_completed_no_payment(client: AsyncClient, db_session: AsyncSession):
    """checkout.session.completed with no payment record → log warning, return."""
    fake_event = {
        "id": "evt_no_payment_001",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_no_payment",
                "payment_intent": "pi_no_payment_001",
                "amount_total": 1000,
            }
        },
    }

    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Should still return 200 (idempotent — no error for missing payment)
    assert webhook_resp.status_code == 200
    assert webhook_resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# checkout.session.completed — Inventory confirmation skipped on exception
# ---------------------------------------------------------------------------


async def test_webhook_checkout_completed_inventory_confirm_exception(
    client: AsyncClient, db_session: AsyncSession
):
    """checkout.session.completed: inventory confirm throws exception → log warning, continue."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="75.00")

    user_token = await _register(client, "inv_confirm@test.com")
    order = await _create_order_for_webhook(client, admin_token, user_token, product["id"], qty=1)
    order_id = order["id"]

    session_id = "cs_test_inv_confirm"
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
        "id": "evt_inv_confirm_001",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "payment_intent": "pi_inv_confirm_001",
                "amount_total": 7500,
                "customer_email": "buyer@example.com",
                "customer_details": {"name": "Test Buyer"},
            }
        },
    }

    # Mock inventory confirm to raise exception
    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ), patch(
        "src.payments.webhook_handlers.InventoryService.confirm_reservation",
        side_effect=Exception("Inventory service down"),
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Should still return 200 and mark order as PAID despite inventory error
    assert webhook_resp.status_code == 200

    order_resp = await client.get(
        f"/orders/{order_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert order_resp.json()["status"] == "paid"


# ---------------------------------------------------------------------------
# checkout.session.expired — Payment not found
# ---------------------------------------------------------------------------


async def test_webhook_checkout_expired_no_payment(client: AsyncClient, db_session: AsyncSession):
    """checkout.session.expired with no payment record → log warning, return."""
    fake_event = {
        "id": "evt_no_payment_expire_001",
        "type": "checkout.session.expired",
        "data": {
            "object": {
                "id": "cs_test_no_payment_expire",
            }
        },
    }

    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    assert webhook_resp.status_code == 200
    assert webhook_resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# checkout.session.expired — Inventory release exception
# ---------------------------------------------------------------------------


async def test_webhook_checkout_expired_inventory_release_exception(
    client: AsyncClient, db_session: AsyncSession
):
    """checkout.session.expired: inventory release throws exception → log warning, continue."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="60.00")

    user_token = await _register(client, "inv_release@test.com")
    order = await _create_order_for_webhook(client, admin_token, user_token, product["id"], qty=2)
    order_id = order["id"]

    session_id = "cs_test_inv_release_expire"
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
        "id": "evt_inv_release_expire_001",
        "type": "checkout.session.expired",
        "data": {
            "object": {
                "id": session_id,
            }
        },
    }

    # Mock inventory release to raise exception
    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ), patch(
        "src.payments.webhook_handlers.InventoryService.release_reservation",
        side_effect=Exception("Inventory service down"),
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Should still return 200 and mark order CANCELLED despite inventory error
    assert webhook_resp.status_code == 200

    order_resp = await client.get(
        f"/orders/{order_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert order_resp.json()["status"] == "cancelled"


# ---------------------------------------------------------------------------
# charge.refunded — Payment intent ID missing
# ---------------------------------------------------------------------------


async def test_webhook_charge_refunded_no_payment_intent(client: AsyncClient, db_session: AsyncSession):
    """charge.refunded with no payment_intent → early return, no error."""
    fake_event = {
        "id": "evt_no_intent_001",
        "type": "charge.refunded",
        "data": {
            "object": {
                # No payment_intent field
                "id": "ch_test_no_intent",
            }
        },
    }

    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Should return 200 (idempotent — no error for missing intent)
    assert webhook_resp.status_code == 200


# ---------------------------------------------------------------------------
# charge.refunded — Payment not found by intent ID
# ---------------------------------------------------------------------------


async def test_webhook_charge_refunded_no_payment_found(client: AsyncClient, db_session: AsyncSession):
    """charge.refunded for non-existent payment intent → log warning, return."""
    fake_event = {
        "id": "evt_refund_no_payment_001",
        "type": "charge.refunded",
        "data": {
            "object": {
                "payment_intent": "pi_nonexistent_refund",
                "id": "ch_test_refund",
            }
        },
    }

    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Should return 200 (no error for missing payment)
    assert webhook_resp.status_code == 200


# ---------------------------------------------------------------------------
# charge.refunded — Successful refund via payment intent
# ---------------------------------------------------------------------------


async def test_webhook_charge_refunded_success(client: AsyncClient, db_session: AsyncSession):
    """charge.refunded finds payment by intent ID and marks as REFUNDED."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, price="100.00")

    user_token = await _register(client, "refund_success@test.com")
    order = await _create_order_for_webhook(client, admin_token, user_token, product["id"], qty=1)
    order_id = order["id"]

    session_id = "cs_test_refund_success"
    payment_intent_id = "pi_refund_success_001"
    mock_session = MagicMock()
    mock_session.id = session_id
    mock_session.url = "https://checkout.stripe.com/pay/cs_test"
    with patch("src.payments.service.stripe.checkout.Session.create", return_value=mock_session):
        await client.post(
            "/payments/checkout",
            json={"order_id": order_id},
            headers={"Authorization": f"Bearer {user_token}"},
        )

    # First complete the payment
    fake_complete_event = {
        "id": "evt_refund_complete_001",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": session_id,
                "payment_intent": payment_intent_id,
                "amount_total": 10000,
            }
        },
    }
    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_complete_event,
    ):
        await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Now send charge.refunded event
    fake_refund_event = {
        "id": "evt_refund_001",
        "type": "charge.refunded",
        "data": {
            "object": {
                "payment_intent": payment_intent_id,
                "id": "ch_test_refund",
            }
        },
    }

    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_refund_event,
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    assert webhook_resp.status_code == 200

    # Verify payment is REFUNDED
    pay_resp = await client.get(
        f"/payments/{order_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert pay_resp.json()["status"] == "refunded"


# ---------------------------------------------------------------------------
# route_event — Unknown event type
# ---------------------------------------------------------------------------


async def test_webhook_unhandled_event_type(client: AsyncClient, db_session: AsyncSession):
    """Webhook with unknown event type → log debug, no error."""
    fake_event = {
        "id": "evt_unknown_001",
        "type": "unknown.event.type",
        "data": {"object": {"id": "unknown"}},
    }

    with patch(
        "src.payments.webhook_handler.stripe.Webhook.construct_event",
        return_value=fake_event,
    ):
        webhook_resp = await client.post(
            "/payments/webhook",
            content=b'{"test": "payload"}',
            headers={"stripe-signature": "t=123,v1=abc"},
        )

    # Should return 200 (idempotent)
    assert webhook_resp.status_code == 200
    assert webhook_resp.json() == {"status": "ok"}
