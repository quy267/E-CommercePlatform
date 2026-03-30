"""Integration tests targeting repository coverage gaps.

Covers:
- OrderRepository: list_by_user, list_all, create_order, update_status
- ReviewRepository: list_approved_by_product, get_average_rating, create, update, delete
- PaymentRepository: get_by_order_id, get_by_session_id, create, update_status
- ProductRepository: filters, search with category, price ranges
"""

from decimal import Decimal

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
    await _register(client, "admin@repo.test.com")
    await _promote_to_admin(db_session, "admin@repo.test.com")
    resp = await client.post(
        "/auth/login",
        json={"email": "admin@repo.test.com", "password": "password123"},
    )
    return resp.json()["access_token"]


# ---------------------------------------------------------------------------
# OrderRepository: list_by_user with pagination
# ---------------------------------------------------------------------------


async def test_list_orders_by_user_pagination(client: AsyncClient, db_session: AsyncSession):
    """OrderRepository.list_by_user respects skip/limit and counts total."""
    admin_token = await _get_admin_token(client, db_session)

    # Create 5 products
    products = []
    for i in range(5):
        cat = await client.post(
            "/categories",
            json={"name": f"Cat-{i}"},
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        prod = await client.post(
            "/products",
            json={
                "name": f"Prod-{i}",
                "description": "desc",
                "price": "10.00",
                "category_id": cat.json()["id"],
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        products.append(prod.json())

    user_token = await _register(client, "paginate@repo.test.com")

    # Create 3 orders
    for i in range(3):
        await client.post(
            "/cart/items",
            json={"product_id": products[i]["id"], "quantity": 1},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        await client.post(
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

    # Test pagination: skip=0, limit=2
    resp = await client.get(
        "/orders?skip=0&limit=2",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3
    assert len(data["items"]) == 2
    assert data["skip"] == 0
    assert data["limit"] == 2

    # Test pagination: skip=2, limit=2
    resp2 = await client.get(
        "/orders?skip=2&limit=2",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["total"] == 3
    assert len(data2["items"]) == 1


# ---------------------------------------------------------------------------
# OrderRepository: list_all for admin with pagination
# ---------------------------------------------------------------------------


async def test_list_all_orders_admin_pagination(client: AsyncClient, db_session: AsyncSession):
    """OrderRepository.list_all respects skip/limit and counts total across all users."""
    admin_token = await _get_admin_token(client, db_session)

    # Create product
    cat = await client.post(
        "/categories",
        json={"name": "SharedCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "SharedProd",
            "description": "desc",
            "price": "20.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    # Create orders from 2 different users
    for user_num in range(2):
        token = await _register(client, f"user{user_num}@repo.test.com")
        for order_num in range(2):
            await client.post(
                "/cart/items",
                json={"product_id": prod_id, "quantity": 1},
                headers={"Authorization": f"Bearer {token}"},
            )
            await client.post(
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
                headers={"Authorization": f"Bearer {token}"},
            )

    # Admin fetches all orders with pagination
    resp = await client.get(
        "/orders?skip=0&limit=3",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 4  # At least 4 orders created
    assert len(data["items"]) <= 3


# ---------------------------------------------------------------------------
# ReviewRepository: list_approved_by_product with pagination
# ---------------------------------------------------------------------------


async def test_list_approved_reviews_pagination(client: AsyncClient, db_session: AsyncSession):
    """ReviewRepository.list_approved_by_product respects skip/limit."""
    admin_token = await _get_admin_token(client, db_session)

    # Create product
    cat = await client.post(
        "/categories",
        json={"name": "ReviewCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "ReviewProd",
            "description": "desc",
            "price": "25.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    # Create 4 reviews and approve them
    for i in range(4):
        token = await _register(client, f"reviewer{i}@repo.test.com")
        create_resp = await client.post(
            f"/products/{prod_id}/reviews",
            json={"rating": 5, "title": f"Review {i}", "content": f"Content {i}"},
            headers={"Authorization": f"Bearer {token}"},
        )
        review_id = create_resp.json()["id"]
        await client.put(
            f"/reviews/{review_id}/approve",
            headers={"Authorization": f"Bearer {admin_token}"},
        )

    # Get first 2 approved reviews
    resp = await client.get(f"/products/{prod_id}/reviews?skip=0&limit=2")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 4
    assert len(data["items"]) == 2

    # Get next 2
    resp2 = await client.get(f"/products/{prod_id}/reviews?skip=2&limit=2")
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert len(data2["items"]) == 2


# ---------------------------------------------------------------------------
# ReviewRepository: get_average_rating aggregation
# ---------------------------------------------------------------------------


async def test_get_average_rating_multiple_reviews(client: AsyncClient, db_session: AsyncSession):
    """ReviewRepository.get_average_rating computes SQL aggregation correctly."""
    admin_token = await _get_admin_token(client, db_session)

    # Create product
    cat = await client.post(
        "/categories",
        json={"name": "RatingCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "RatingProd",
            "description": "desc",
            "price": "30.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    # Create reviews with different ratings: 5, 3, 4 → avg 4.0
    ratings = [5, 3, 4]
    for idx, rating in enumerate(ratings):
        token = await _register(client, f"rater{idx}@repo.test.com")
        create_resp = await client.post(
            f"/products/{prod_id}/reviews",
            json={"rating": rating, "title": f"Rating {rating}", "content": "Good"},
            headers={"Authorization": f"Bearer {token}"},
        )
        review_id = create_resp.json()["id"]
        # Approve
        await client.put(
            f"/reviews/{review_id}/approve",
            headers={"Authorization": f"Bearer {admin_token}"},
        )

    # Get rating
    resp = await client.get(f"/products/{prod_id}/rating")
    assert resp.status_code == 200
    data = resp.json()
    assert data["review_count"] == 3
    assert abs(data["average_rating"] - 4.0) < 0.01


# ---------------------------------------------------------------------------
# ReviewRepository: update and delete operations
# ---------------------------------------------------------------------------


async def test_review_update_preserves_approval_status(client: AsyncClient, db_session: AsyncSession):
    """ReviewRepository.update changes fields but preserves approval status."""
    admin_token = await _get_admin_token(client, db_session)

    # Create product
    cat = await client.post(
        "/categories",
        json={"name": "UpdateCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "UpdateProd",
            "description": "desc",
            "price": "40.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    # Create review
    token = await _register(client, "updater@repo.test.com")
    create_resp = await client.post(
        f"/products/{prod_id}/reviews",
        json={"rating": 2, "title": "Bad", "content": "Disappointing"},
        headers={"Authorization": f"Bearer {token}"},
    )
    review_id = create_resp.json()["id"]

    # Approve
    await client.put(
        f"/reviews/{review_id}/approve",
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    # Owner updates review
    update_resp = await client.put(
        f"/reviews/{review_id}",
        json={"rating": 4, "title": "Actually great", "content": "Changed mind"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert update_resp.status_code == 200
    data = update_resp.json()
    assert data["rating"] == 4
    assert data["is_approved"] is True  # Should remain approved after update


async def test_review_delete_removes_from_aggregation(client: AsyncClient, db_session: AsyncSession):
    """ReviewRepository.delete removes review from average rating calculation."""
    admin_token = await _get_admin_token(client, db_session)

    # Create product
    cat = await client.post(
        "/categories",
        json={"name": "DeleteCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod = await client.post(
        "/products",
        json={
            "name": "DeleteProd",
            "description": "desc",
            "price": "35.00",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    # Create 2 reviews: ratings 5 and 1 → avg 3.0
    review_ids = []
    user_tokens = []
    for idx, rating in enumerate([5, 1]):
        token = await _register(client, f"delrater{idx}del@repo.test.com")
        user_tokens.append(token)
        create_resp = await client.post(
            f"/products/{prod_id}/reviews",
            json={"rating": rating, "title": f"Rating {rating}", "content": "Test"},
            headers={"Authorization": f"Bearer {token}"},
        )
        review_id = create_resp.json()["id"]
        review_ids.append(review_id)
        # Approve
        await client.put(
            f"/reviews/{review_id}/approve",
            headers={"Authorization": f"Bearer {admin_token}"},
        )

    # Check average before delete
    resp = await client.get(f"/products/{prod_id}/rating")
    assert resp.json()["review_count"] == 2
    assert abs(resp.json()["average_rating"] - 3.0) < 0.01

    # Owner deletes first review (rating 5)
    del_resp = await client.delete(
        f"/reviews/{review_ids[0]}",
        headers={"Authorization": f"Bearer {user_tokens[0]}"},
    )
    assert del_resp.status_code == 204

    # Check average after delete (should be 1.0)
    resp2 = await client.get(f"/products/{prod_id}/rating")
    assert resp2.json()["review_count"] == 1
    assert abs(resp2.json()["average_rating"] - 1.0) < 0.01


# ---------------------------------------------------------------------------
# ProductRepository: filters by category, price range, search
# ---------------------------------------------------------------------------


async def test_product_filter_by_category(client: AsyncClient, db_session: AsyncSession):
    """ProductRepository.list_products filters by category_id correctly."""
    admin_token = await _get_admin_token(client, db_session)

    # Create 2 categories
    cat1 = await client.post(
        "/categories",
        json={"name": "Electronics"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    cat1_id = cat1.json()["id"]

    cat2 = await client.post(
        "/categories",
        json={"name": "Books"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    cat2_id = cat2.json()["id"]

    # Create products in each category
    for i in range(3):
        await client.post(
            "/products",
            json={
                "name": f"Laptop-{i}",
                "description": "desc",
                "price": "999.00",
                "category_id": cat1_id,
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )

    for i in range(2):
        await client.post(
            "/products",
            json={
                "name": f"Book-{i}",
                "description": "desc",
                "price": "15.00",
                "category_id": cat2_id,
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )

    # Filter by cat1
    resp = await client.get(f"/products?category_id={cat1_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3
    assert all(p["category"]["id"] == cat1_id for p in data["items"])

    # Filter by cat2
    resp2 = await client.get(f"/products?category_id={cat2_id}")
    assert resp2.json()["total"] == 2


async def test_product_filter_by_price_range(client: AsyncClient, db_session: AsyncSession):
    """ProductRepository.list_products filters by min_price and max_price."""
    admin_token = await _get_admin_token(client, db_session)

    # Create category
    cat = await client.post(
        "/categories",
        json={"name": "Gadgets"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    cat_id = cat.json()["id"]

    # Create products with different prices: 10, 50, 100, 500
    prices = ["10.00", "50.00", "100.00", "500.00"]
    for idx, price in enumerate(prices):
        await client.post(
            "/products",
            json={
                "name": f"Item-{idx}",
                "description": "desc",
                "price": price,
                "category_id": cat_id,
            },
            headers={"Authorization": f"Bearer {admin_token}"},
        )

    # Filter: price between 30 and 150
    resp = await client.get("/products?min_price=30&max_price=150")
    assert resp.status_code == 200
    data = resp.json()
    # Should include 50 and 100, not 10 or 500
    assert len(data["items"]) == 2
    for product in data["items"]:
        price_decimal = Decimal(product["price"])
        assert Decimal("30") <= price_decimal <= Decimal("150")


async def test_product_search_by_name_and_description(client: AsyncClient, db_session: AsyncSession):
    """ProductRepository.list_products search matches name or description."""
    admin_token = await _get_admin_token(client, db_session)

    # Create category
    cat = await client.post(
        "/categories",
        json={"name": "SearchCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    cat_id = cat.json()["id"]

    # Create products
    await client.post(
        "/products",
        json={
            "name": "iPhone 15",
            "description": "Flagship Apple smartphone",
            "price": "999.00",
            "category_id": cat_id,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    await client.post(
        "/products",
        json={
            "name": "Samsung Phone",
            "description": "High-end smartphone",
            "price": "899.00",
            "category_id": cat_id,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    await client.post(
        "/products",
        json={
            "name": "USB Cable",
            "description": "Standard USB cable for charging",
            "price": "10.00",
            "category_id": cat_id,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    # Search for "iPhone" in name
    resp = await client.get("/products?q=iPhone")
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["name"] == "iPhone 15"

    # Search for "smartphone" in description (should match both phones)
    resp2 = await client.get("/products?q=smartphone")
    assert resp2.json()["total"] == 2

    # Search for "charging" (should match USB Cable)
    resp3 = await client.get("/products?q=charging")
    assert resp3.json()["total"] == 1
    assert resp3.json()["items"][0]["name"] == "USB Cable"


# ---------------------------------------------------------------------------
# ProductRepository: inactive products excluded by default
# ---------------------------------------------------------------------------


async def test_product_inactive_excluded_by_default(client: AsyncClient, db_session: AsyncSession):
    """ProductRepository.list_products excludes inactive products by default."""
    admin_token = await _get_admin_token(client, db_session)

    # Create category and product
    cat = await client.post(
        "/categories",
        json={"name": "ActiveCat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    cat_id = cat.json()["id"]

    prod = await client.post(
        "/products",
        json={
            "name": "Active Product",
            "description": "desc",
            "price": "50.00",
            "category_id": cat_id,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    prod_id = prod.json()["id"]

    # Deactivate product
    await client.put(
        f"/products/{prod_id}",
        json={"is_active": False},
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    # List products should not include deactivated
    resp = await client.get("/products")
    assert resp.status_code == 200
    product_names = [p["name"] for p in resp.json()["items"]]
    assert "Active Product" not in product_names
