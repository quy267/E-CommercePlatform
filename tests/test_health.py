"""Tests for the health check endpoint."""

from httpx import AsyncClient


async def test_health_check_returns_200(client: AsyncClient):
    """GET /health should return 200 with healthy status."""
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


async def test_health_check_response_format(client: AsyncClient):
    """Health response should be JSON with 'status' key."""
    response = await client.get("/health")
    data = response.json()
    assert "status" in data
    assert isinstance(data["status"], str)
