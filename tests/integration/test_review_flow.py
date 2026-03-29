"""Integration tests for review endpoints and rating aggregation."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


# ---------------------------------------------------------------------------
# Shared helpers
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
    await _register(client, "admin@rev.example.com")
    await _promote_to_admin(db_session, "admin@rev.example.com")
    resp = await client.post(
        "/auth/login",
        json={"email": "admin@rev.example.com", "password": "password123"},
    )
    return resp.json()["access_token"]


async def _setup_product(
    client: AsyncClient, admin_token: str, name: str = "ReviewProduct"
) -> dict:
    cat = await client.post(
        "/categories",
        json={"name": f"RevCat-{name}"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert cat.status_code == 201, cat.text
    prod = await client.post(
        "/products",
        json={
            "name": name,
            "description": "desc",
            "price": "29.99",
            "category_id": cat.json()["id"],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert prod.status_code == 201, prod.text
    return prod.json()


async def _create_review(
    client: AsyncClient,
    token: str,
    product_id: int,
    rating: int = 5,
    title: str = "Great",
    content: str = "Loved it",
) -> dict:
    resp = await client.post(
        f"/products/{product_id}/reviews",
        json={"rating": rating, "title": title, "content": content},
        headers={"Authorization": f"Bearer {token}"},
    )
    return resp


# ---------------------------------------------------------------------------
# POST /products/{product_id}/reviews
# ---------------------------------------------------------------------------


async def test_create_review_success(client: AsyncClient, db_session: AsyncSession):
    """Authenticated user can create a review."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token)

    user_token = await _register(client, "reviewer@example.com")
    resp = await _create_review(client, user_token, product["id"], rating=4)

    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["product_id"] == product["id"]
    assert data["rating"] == 4
    assert data["is_approved"] is False  # starts unapproved


async def test_create_review_requires_auth(client: AsyncClient, db_session: AsyncSession):
    """Unauthenticated request returns 401."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="AuthProd")

    resp = await client.post(
        f"/products/{product['id']}/reviews",
        json={"rating": 3, "title": "Test", "content": "Test"},
    )
    assert resp.status_code == 401


async def test_create_review_invalid_rating(client: AsyncClient, db_session: AsyncSession):
    """Rating outside 1-5 is rejected with 422."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="RatingProd")

    user_token = await _register(client, "rater@example.com")
    resp = await client.post(
        f"/products/{product['id']}/reviews",
        json={"rating": 6, "title": "Bad", "content": "Bad"},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Duplicate review
# ---------------------------------------------------------------------------


async def test_duplicate_review_rejected(client: AsyncClient, db_session: AsyncSession):
    """Second review by same user for same product returns 409."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="DupProd")

    user_token = await _register(client, "dup@example.com")
    resp1 = await _create_review(client, user_token, product["id"], rating=5)
    assert resp1.status_code == 201

    resp2 = await _create_review(client, user_token, product["id"], rating=3)
    assert resp2.status_code == 409


# ---------------------------------------------------------------------------
# GET /products/{product_id}/reviews — approved only
# ---------------------------------------------------------------------------


async def test_unapproved_not_in_list(client: AsyncClient, db_session: AsyncSession):
    """Newly created (unapproved) review does not appear in public list."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="UnapprovedProd")

    user_token = await _register(client, "unapp@example.com")
    create_resp = await _create_review(client, user_token, product["id"], rating=4)
    assert create_resp.status_code == 201

    resp = await client.get(f"/products/{product['id']}/reviews")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["items"] == []


async def test_full_review_flow(client: AsyncClient, db_session: AsyncSession):
    """Create review → admin approves → review appears in list."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="FlowProd")

    user_token = await _register(client, "flow@example.com")
    create_resp = await _create_review(
        client, user_token, product["id"], rating=5, title="Excellent", content="Top notch"
    )
    assert create_resp.status_code == 201
    review_id = create_resp.json()["id"]

    # Before approval: list is empty
    list_resp = await client.get(f"/products/{product['id']}/reviews")
    assert list_resp.json()["total"] == 0

    # Admin approves
    approve_resp = await client.put(
        f"/reviews/{review_id}/approve",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["is_approved"] is True

    # After approval: review appears
    list_resp2 = await client.get(f"/products/{product['id']}/reviews")
    assert list_resp2.json()["total"] == 1
    assert list_resp2.json()["items"][0]["title"] == "Excellent"


# ---------------------------------------------------------------------------
# GET /products/{product_id}/rating
# ---------------------------------------------------------------------------


async def test_rating_calculation(client: AsyncClient, db_session: AsyncSession):
    """Average rating computed correctly from multiple approved reviews."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="RatingCalcProd")

    # Three users submit reviews with ratings 4, 2, 3 → avg = 3.0
    for i, rating in enumerate([4, 2, 3]):
        token = await _register(client, f"rater{i}@example.com")
        resp = await _create_review(client, token, product["id"], rating=rating)
        assert resp.status_code == 201
        # Admin approves each
        await client.put(
            f"/reviews/{resp.json()['id']}/approve",
            headers={"Authorization": f"Bearer {admin_token}"},
        )

    rating_resp = await client.get(f"/products/{product['id']}/rating")
    assert rating_resp.status_code == 200
    data = rating_resp.json()
    assert data["review_count"] == 3
    assert abs(data["average_rating"] - 3.0) < 0.01


async def test_rating_no_reviews(client: AsyncClient, db_session: AsyncSession):
    """Rating endpoint returns None average and 0 count when no approved reviews."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="EmptyRatingProd")

    rating_resp = await client.get(f"/products/{product['id']}/rating")
    assert rating_resp.status_code == 200
    data = rating_resp.json()
    assert data["average_rating"] is None
    assert data["review_count"] == 0


# ---------------------------------------------------------------------------
# PUT /reviews/{id} — owner edit
# ---------------------------------------------------------------------------


async def test_update_review_owner(client: AsyncClient, db_session: AsyncSession):
    """Owner can update their review content."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="EditProd")

    user_token = await _register(client, "editor@example.com")
    create_resp = await _create_review(client, user_token, product["id"], rating=3)
    review_id = create_resp.json()["id"]

    update_resp = await client.put(
        f"/reviews/{review_id}",
        json={"rating": 5, "title": "Changed my mind"},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["rating"] == 5
    assert update_resp.json()["title"] == "Changed my mind"


async def test_update_review_non_owner_forbidden(client: AsyncClient, db_session: AsyncSession):
    """Another user cannot edit someone else's review."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="EditForbidProd")

    owner_token = await _register(client, "own2@example.com")
    other_token = await _register(client, "other2@example.com")

    create_resp = await _create_review(client, owner_token, product["id"], rating=4)
    review_id = create_resp.json()["id"]

    resp = await client.put(
        f"/reviews/{review_id}",
        json={"rating": 1},
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# DELETE /reviews/{id}
# ---------------------------------------------------------------------------


async def test_delete_review_owner(client: AsyncClient, db_session: AsyncSession):
    """Owner can delete their review."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="DelProd")

    user_token = await _register(client, "deleter@example.com")
    create_resp = await _create_review(client, user_token, product["id"], rating=2)
    review_id = create_resp.json()["id"]

    del_resp = await client.delete(
        f"/reviews/{review_id}",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert del_resp.status_code == 204


async def test_delete_review_admin(client: AsyncClient, db_session: AsyncSession):
    """Admin can delete any review."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="AdminDelProd")

    user_token = await _register(client, "victim@example.com")
    create_resp = await _create_review(client, user_token, product["id"], rating=1)
    review_id = create_resp.json()["id"]

    del_resp = await client.delete(
        f"/reviews/{review_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert del_resp.status_code == 204


# ---------------------------------------------------------------------------
# PUT /reviews/{id}/approve — admin only
# ---------------------------------------------------------------------------


async def test_approve_requires_admin(client: AsyncClient, db_session: AsyncSession):
    """Non-admin cannot approve reviews."""
    admin_token = await _get_admin_token(client, db_session)
    product = await _setup_product(client, admin_token, name="ApproveProd")

    user_token = await _register(client, "nonadmin@example.com")
    create_resp = await _create_review(client, user_token, product["id"], rating=4)
    review_id = create_resp.json()["id"]

    resp = await client.put(
        f"/reviews/{review_id}/approve",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 403
