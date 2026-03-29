"""Database test helpers."""

from sqlalchemy.ext.asyncio import AsyncSession

from src.infra.database import Base


async def create_tables(session: AsyncSession) -> None:
    """Create all tables in the test database."""
    async with session.bind.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def drop_tables(session: AsyncSession) -> None:
    """Drop all tables in the test database."""
    async with session.bind.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
