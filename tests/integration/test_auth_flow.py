"""Integration tests for the authentication flow."""

from httpx import AsyncClient


async def test_register_and_login_flow(client: AsyncClient):
    """Full flow: register → login → access /me."""
    # Register
    reg_resp = await client.post("/auth/register", json={
        "email": "user@example.com",
        "password": "password123",
        "full_name": "Test User",
    })
    assert reg_resp.status_code == 201
    tokens = reg_resp.json()
    assert "access_token" in tokens
    assert "refresh_token" in tokens

    # Access profile with token
    me_resp = await client.get("/auth/me", headers={
        "Authorization": f"Bearer {tokens['access_token']}"
    })
    assert me_resp.status_code == 200
    user = me_resp.json()
    assert user["email"] == "user@example.com"
    assert user["full_name"] == "Test User"
    assert user["role"] == "customer"
    assert "password_hash" not in user


async def test_login_returns_tokens(client: AsyncClient):
    """Login with valid credentials returns tokens."""
    # Register first
    await client.post("/auth/register", json={
        "email": "login@example.com",
        "password": "password123",
        "full_name": "Login User",
    })

    # Login
    login_resp = await client.post("/auth/login", json={
        "email": "login@example.com",
        "password": "password123",
    })
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.json()


async def test_login_wrong_password(client: AsyncClient):
    """Login with wrong password returns 401."""
    await client.post("/auth/register", json={
        "email": "wrong@example.com",
        "password": "password123",
        "full_name": "Wrong Pass",
    })

    resp = await client.post("/auth/login", json={
        "email": "wrong@example.com",
        "password": "wrongpassword",
    })
    assert resp.status_code == 401


async def test_register_duplicate_email(client: AsyncClient):
    """Duplicate email registration returns 409."""
    payload = {
        "email": "dup@example.com",
        "password": "password123",
        "full_name": "First User",
    }
    await client.post("/auth/register", json=payload)
    resp = await client.post("/auth/register", json=payload)
    assert resp.status_code == 409


async def test_refresh_token_flow(client: AsyncClient):
    """Refresh token produces new access token."""
    reg_resp = await client.post("/auth/register", json={
        "email": "refresh@example.com",
        "password": "password123",
        "full_name": "Refresh User",
    })
    tokens = reg_resp.json()

    refresh_resp = await client.post("/auth/refresh", json={
        "refresh_token": tokens["refresh_token"],
    })
    assert refresh_resp.status_code == 200
    new_tokens = refresh_resp.json()
    assert "access_token" in new_tokens
    assert "refresh_token" in new_tokens


async def test_update_profile(client: AsyncClient):
    """PUT /auth/me updates user profile."""
    reg_resp = await client.post("/auth/register", json={
        "email": "update@example.com",
        "password": "password123",
        "full_name": "Original Name",
    })
    token = reg_resp.json()["access_token"]

    update_resp = await client.put(
        "/auth/me",
        json={"full_name": "Updated Name"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["full_name"] == "Updated Name"


async def test_access_without_token(client: AsyncClient):
    """Accessing protected endpoint without token returns 401."""
    resp = await client.get("/auth/me")
    assert resp.status_code == 401


async def test_access_with_invalid_token(client: AsyncClient):
    """Accessing protected endpoint with invalid token returns 401."""
    resp = await client.get("/auth/me", headers={
        "Authorization": "Bearer invalid-token-here"
    })
    assert resp.status_code == 401
