"""FastAPI dependencies for authentication and authorization."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import User, UserRole
from src.auth.repository import UserRepository
from src.core.exceptions import ForbiddenException, UnauthorizedException
from src.core.security import decode_token, oauth2_scheme
from src.infra.database import get_session


def get_user_repo(session: AsyncSession = Depends(get_session)) -> UserRepository:
    """Dependency for UserRepository."""
    return UserRepository(session)


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    repo: UserRepository = Depends(get_user_repo),
) -> User:
    """Extract and validate user from JWT token."""
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise UnauthorizedException(detail="Invalid token type")
    user_id = payload.get("sub")
    if user_id is None:
        raise UnauthorizedException(detail="Invalid token payload")
    user = await repo.get_by_id(int(user_id))
    if user is None:
        raise UnauthorizedException(detail="User not found")
    if not user.is_active:
        raise UnauthorizedException(detail="Account is deactivated")
    return user


async def get_current_active_user(
    user: User = Depends(get_current_user),
) -> User:
    """Ensure the current user is active."""
    if not user.is_active:
        raise UnauthorizedException(detail="Account is deactivated")
    return user


async def require_admin(
    user: User = Depends(get_current_active_user),
) -> User:
    """Ensure the current user has admin role."""
    if user.role != UserRole.ADMIN:
        raise ForbiddenException(detail="Admin access required")
    return user
