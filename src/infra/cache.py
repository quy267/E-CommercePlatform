"""Redis async client for caching and Celery broker."""

import asyncio
from collections.abc import AsyncGenerator

import redis.asyncio as aioredis

from src.core.config import settings

# Global Redis client with lock for thread-safe initialization
_redis_client: aioredis.Redis | None = None
_redis_lock = asyncio.Lock()


async def get_redis_client() -> aioredis.Redis:
    """Get or create the Redis client singleton (thread-safe)."""
    global _redis_client
    if _redis_client is None:
        async with _redis_lock:
            if _redis_client is None:  # double-check after acquiring lock
                _redis_client = aioredis.from_url(
                    settings.REDIS_URL,
                    encoding="utf-8",
                    decode_responses=True,
                )
    return _redis_client


async def get_redis() -> AsyncGenerator[aioredis.Redis, None]:
    """FastAPI dependency that yields a Redis client."""
    client = await get_redis_client()
    yield client


async def close_redis() -> None:
    """Close Redis connection on app shutdown (best-effort)."""
    global _redis_client
    if _redis_client is not None:
        try:
            await _redis_client.close()
        except Exception:
            pass  # Best-effort cleanup on shutdown
        _redis_client = None
