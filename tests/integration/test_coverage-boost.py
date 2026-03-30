"""Targeted integration tests to boost coverage above 90%.

Covers: cart CRUD, product search/filters, order listing, review CRUD,
inventory admin, webhook handler edge cases, auth error paths.
"""

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User, UserRole
from src.core.security import create_access_token

SHIPPING = {"street": "1 Main St", "city": "Test", "state": "CA", "zip_code": "90210", "country": "US"}


# ---------------------------------------------------------------------------
# Helpers (same pattern as existing integration tests)
# ---------------------------------------------------------------------------


async def _register(client: AsyncClient, email: str) -> str:
    r = await client.post("/auth/register", json={
        "email": email, "password": "password123", "full_name": "Test User"
    })
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


async def _get_admin_token(client: AsyncClient, db_session: AsyncSession) -> str:
    await _register(client, "covadmin@test.com")
    stmt = update(User).where(User.email == "covadmin@test.com").values(role=UserRole.ADMIN)
    await db_session.execute(stmt)
    await db_session.flush()
    r = await client.post("/auth/login", json={"email": "covadmin@test.com", "password": "password123"})
    return r.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _create_product(client, admin_token, name="CovProd", price="10.00", cat_name="CovCat"):
    cat = await client.post("/categories", json={"name": cat_name}, headers=_auth(admin_token))
    assert cat.status_code == 201, cat.text
    prod = await client.post("/products", json={
        "name": name, "description": f"A {name}", "price": price, "category_id": cat.json()["id"]
    }, headers=_auth(admin_token))
    assert prod.status_code == 201, prod.text
    return prod.json(), cat.json()


# ---------------------------------------------------------------------------
# Cart CRUD — covers cart/repository.py add, update, remove, clear
# ---------------------------------------------------------------------------


async def test_cart_full_lifecycle(client: AsyncClient, db_session: AsyncSession):
    """Exercise all cart operations: add, update, remove, clear."""
    admin_token = await _get_admin_token(client, db_session)
    cust_token = await _register(client, "cartcov@test.com")
    prod, _ = await _create_product(client, admin_token, "CartProd", "5.00", "CartCat")

    # Add to cart
    r = await client.post("/cart/items", json={"product_id": prod["id"], "quantity": 2}, headers=_auth(cust_token))
    assert r.status_code in (200, 201)
    item_id = r.json()["items"][0]["id"]

    # Get cart
    r = await client.get("/cart", headers=_auth(cust_token))
    assert r.status_code == 200
    assert r.json()["item_count"] == 1

    # Update quantity
    r = await client.put(f"/cart/items/{item_id}", json={"quantity": 5}, headers=_auth(cust_token))
    assert r.status_code == 200
    assert r.json()["items"][0]["quantity"] == 5

    # Add same product again (increments)
    r = await client.post("/cart/items", json={"product_id": prod["id"], "quantity": 1}, headers=_auth(cust_token))
    assert r.status_code == 201
    assert r.json()["items"][0]["quantity"] == 6

    # Remove item
    r = await client.delete(f"/cart/items/{item_id}", headers=_auth(cust_token))
    assert r.status_code == 200
    assert r.json()["item_count"] == 0

    # Add again then clear
    await client.post("/cart/items", json={"product_id": prod["id"], "quantity": 1}, headers=_auth(cust_token))
    r = await client.delete("/cart", headers=_auth(cust_token))
    assert r.status_code == 200
    assert r.json()["item_count"] == 0


# ---------------------------------------------------------------------------
# Product search/filters — covers products/repository.py _build_filters
# ---------------------------------------------------------------------------


async def test_product_search_and_filters(client: AsyncClient, db_session: AsyncSession):
    """Test product search, category filter, price range."""
    admin_token = await _get_admin_token(client, db_session)
    cat = await client.post("/categories", json={"name": "Electronics"}, headers=_auth(admin_token))
    cid = cat.json()["id"]

    for name, price in [("Laptop", "999.99"), ("Mouse", "25.00"), ("Keyboard", "75.00")]:
        await client.post("/products", json={
            "name": name, "description": f"A {name.lower()}", "price": price, "category_id": cid
        }, headers=_auth(admin_token))

    # Search by name
    r = await client.get("/products", params={"q": "Laptop"})
    assert r.status_code == 200
    assert r.json()["total"] == 1

    # Filter by price range
    r = await client.get("/products", params={"min_price": "20", "max_price": "80"})
    assert r.status_code == 200
    assert r.json()["total"] == 2

    # Filter by category
    r = await client.get(f"/categories/{cid}/products")
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# Product update + delete — covers repository update/delete
# ---------------------------------------------------------------------------


async def test_product_update_and_delete(client: AsyncClient, db_session: AsyncSession):
    """Test product update and delete paths."""
    admin_token = await _get_admin_token(client, db_session)
    prod, _ = await _create_product(client, admin_token, "TempItem", "10.00", "MiscCat")

    r = await client.put(f"/products/{prod['id']}", json={"name": "Updated", "price": "15.00"},
                         headers=_auth(admin_token))
    assert r.status_code == 200
    assert r.json()["name"] == "Updated"

    r = await client.delete(f"/products/{prod['id']}", headers=_auth(admin_token))
    assert r.status_code == 204


# ---------------------------------------------------------------------------
# Order listing — covers orders/repository.py list_by_user, list_all
# ---------------------------------------------------------------------------


async def test_order_listing(client: AsyncClient, db_session: AsyncSession):
    """Test order list endpoints for customer and admin."""
    admin_token = await _get_admin_token(client, db_session)
    cust_token = await _register(client, "ordcov@test.com")
    prod, _ = await _create_product(client, admin_token, "OrdProd", "10.00", "OrdCat")

    await client.post("/cart/items", json={"product_id": prod["id"], "quantity": 1}, headers=_auth(cust_token))
    order = await client.post("/orders", json={"shipping_address": SHIPPING}, headers=_auth(cust_token))
    assert order.status_code == 201, order.text

    # Customer list
    r = await client.get("/orders", headers=_auth(cust_token))
    assert r.status_code == 200
    assert r.json()["total"] == 1

    # Admin list
    r = await client.get("/orders", headers=_auth(admin_token))
    assert r.status_code == 200
    assert r.json()["total"] >= 1

    # Order detail
    oid = order.json()["id"]
    r = await client.get(f"/orders/{oid}", headers=_auth(cust_token))
    assert r.status_code == 200
    assert len(r.json()["items"]) == 1


# ---------------------------------------------------------------------------
# Review CRUD — covers reviews/repository.py
# ---------------------------------------------------------------------------


async def test_review_full_crud(client: AsyncClient, db_session: AsyncSession):
    """Test review creation, listing, update, and deletion."""
    admin_token = await _get_admin_token(client, db_session)
    cust_token = await _register(client, "revcov@test.com")
    prod, _ = await _create_product(client, admin_token, "RevProd", "10.00", "RevCat")

    # Create
    r = await client.post(f"/products/{prod['id']}/reviews", json={
        "rating": 4, "title": "Good", "content": "Nice"
    }, headers=_auth(cust_token))
    assert r.status_code == 201
    rid = r.json()["id"]

    # Approve (PUT, not PATCH)
    r = await client.put(f"/reviews/{rid}/approve", headers=_auth(admin_token))
    assert r.status_code == 200

    # List approved
    r = await client.get(f"/products/{prod['id']}/reviews")
    assert r.status_code == 200
    assert r.json()["total"] == 1

    # Rating
    r = await client.get(f"/products/{prod['id']}/rating")
    assert r.status_code == 200
    assert r.json()["average_rating"] == 4.0

    # Update
    r = await client.put(f"/reviews/{rid}", json={"rating": 5}, headers=_auth(cust_token))
    assert r.status_code == 200

    # Delete
    r = await client.delete(f"/reviews/{rid}", headers=_auth(cust_token))
    assert r.status_code == 204


# ---------------------------------------------------------------------------
# Inventory admin — covers inventory endpoints
# ---------------------------------------------------------------------------


async def test_inventory_admin(client: AsyncClient, db_session: AsyncSession):
    """Test inventory stock management."""
    from src.inventory.models import Inventory
    admin_token = await _get_admin_token(client, db_session)
    prod, _ = await _create_product(client, admin_token, "InvProd", "10.00", "InvCat")

    # Seed inventory record (normally created by ensure_inventory in order flow)
    inv = Inventory(product_id=prod["id"], quantity=50, low_stock_threshold=10)
    db_session.add(inv)
    await db_session.flush()

    r = await client.put(f"/inventory/{prod['id']}", json={"quantity": 100}, headers=_auth(admin_token))
    assert r.status_code == 200

    r = await client.get(f"/inventory/{prod['id']}", headers=_auth(admin_token))
    assert r.status_code == 200
    assert r.json()["quantity"] == 100

    r = await client.get("/inventory/low-stock", headers=_auth(admin_token))
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# Auth error paths
# ---------------------------------------------------------------------------


async def test_auth_invalid_token(client: AsyncClient):
    """Invalid token returns 401."""
    r = await client.get("/auth/me", headers={"Authorization": "Bearer bad-token"})
    assert r.status_code == 401


async def test_auth_deactivated_user(client: AsyncClient, db_session: AsyncSession):
    """Deactivated user gets 401."""
    import bcrypt
    hashed = bcrypt.hashpw(b"pass1234", bcrypt.gensalt()).decode()
    user = User(email="inactive@test.com", password_hash=hashed, full_name="Inactive",
                role=UserRole.CUSTOMER, is_active=False)
    db_session.add(user)
    await db_session.flush()
    token = create_access_token({"sub": str(user.id)})
    r = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


async def test_webhook_missing_signature(client: AsyncClient):
    """Webhook without signature returns 400."""
    r = await client.post("/payments/webhook", content=b'{}',
                          headers={"Content-Type": "application/json"})
    assert r.status_code == 400
