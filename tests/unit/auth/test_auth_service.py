"""Unit tests for AuthService."""

from unittest.mock import AsyncMock, MagicMock

import bcrypt
import pytest

from src.auth.models import User, UserRole
from src.auth.schemas import UserCreate, UserUpdate
from src.auth.service import AuthService
from src.core.exceptions import ConflictException, UnauthorizedException


def _hash_sync(plain: str) -> str:
    """Sync bcrypt hash for test fixture data."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _make_user(**overrides) -> User:
    """Create a mock User object."""
    defaults = {
        "id": 1,
        "email": "test@example.com",
        "password_hash": _hash_sync("password123"),
        "full_name": "Test User",
        "role": UserRole.CUSTOMER,
        "is_active": True,
    }
    defaults.update(overrides)
    user = MagicMock(spec=User)
    for k, v in defaults.items():
        setattr(user, k, v)
    return user


@pytest.fixture
def mock_repo():
    repo = AsyncMock()
    return repo


@pytest.fixture
def service(mock_repo):
    return AuthService(mock_repo)


async def test_register_success(service, mock_repo):
    """Registration creates user and returns tokens."""
    mock_repo.get_by_email.return_value = None
    mock_repo.create.return_value = _make_user()

    data = UserCreate(email="new@example.com", password="password123", full_name="New User")
    result = await service.register(data)

    assert result.access_token
    assert result.refresh_token
    assert result.token_type == "bearer"
    mock_repo.create.assert_called_once()


async def test_register_duplicate_email(service, mock_repo):
    """Registration with existing email raises ConflictException."""
    mock_repo.get_by_email.return_value = _make_user()

    data = UserCreate(email="test@example.com", password="password123", full_name="Dup User")
    with pytest.raises(ConflictException, match="Email already registered"):
        await service.register(data)


async def test_login_success(service, mock_repo):
    """Login with correct credentials returns tokens."""
    mock_repo.get_by_email.return_value = _make_user()

    result = await service.login("test@example.com", "password123")
    assert result.access_token
    assert result.refresh_token


async def test_login_wrong_password(service, mock_repo):
    """Login with wrong password raises UnauthorizedException."""
    mock_repo.get_by_email.return_value = _make_user()

    with pytest.raises(UnauthorizedException, match="Invalid email or password"):
        await service.login("test@example.com", "wrongpassword")


async def test_login_nonexistent_user(service, mock_repo):
    """Login with unknown email raises UnauthorizedException."""
    mock_repo.get_by_email.return_value = None

    with pytest.raises(UnauthorizedException, match="Invalid email or password"):
        await service.login("nobody@example.com", "password123")


async def test_login_inactive_user(service, mock_repo):
    """Login with inactive account raises UnauthorizedException."""
    mock_repo.get_by_email.return_value = _make_user(is_active=False)

    with pytest.raises(UnauthorizedException, match="Account is deactivated"):
        await service.login("test@example.com", "password123")


async def test_refresh_success(service, mock_repo):
    """Valid refresh token produces new tokens."""
    user = _make_user()
    mock_repo.get_by_id.return_value = user

    # Generate a real refresh token first
    from src.core.security import create_refresh_token

    token = create_refresh_token({"sub": str(user.id), "role": user.role.value})
    result = await service.refresh(token)
    assert result.access_token
    assert result.refresh_token


async def test_refresh_with_access_token_fails(service, mock_repo):
    """Access token cannot be used as refresh token."""
    from src.core.security import create_access_token

    token = create_access_token({"sub": "1", "role": "customer"})
    with pytest.raises(UnauthorizedException, match="Invalid token type"):
        await service.refresh(token)


async def test_update_me_changes_name(service, mock_repo):
    """Updating full_name persists the change."""
    user = _make_user()
    mock_repo.update.return_value = user

    data = UserUpdate(full_name="Updated Name")
    await service.update_me(user, data)
    mock_repo.update.assert_called_once()


async def test_update_me_changes_password(service, mock_repo):
    """Updating password hashes the new password."""
    user = _make_user()
    mock_repo.update.return_value = user

    data = UserUpdate(password="newpassword123")
    await service.update_me(user, data)

    call_kwargs = mock_repo.update.call_args[1]
    assert "password_hash" in call_kwargs
    assert bcrypt.checkpw(b"newpassword123", call_kwargs["password_hash"].encode("utf-8"))
