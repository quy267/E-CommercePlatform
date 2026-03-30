"""Authentication business logic."""

from src.auth.models import User
from src.auth.repository import UserRepository
from src.auth.schemas import TokenResponse, UserCreate, UserUpdate
from src.core.exceptions import ConflictException, UnauthorizedException
from src.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


class AuthService:
    """Service handling registration, login, token refresh, and profile updates."""

    def __init__(self, repo: UserRepository):
        self.repo = repo

    def _generate_tokens(self, user: User) -> TokenResponse:
        """Generate access + refresh token pair for a user."""
        token_data = {"sub": str(user.id), "role": user.role.value}
        return TokenResponse(
            access_token=create_access_token(token_data),
            refresh_token=create_refresh_token(token_data),
        )

    async def register(self, data: UserCreate) -> TokenResponse:
        """Register a new user. Raises ConflictException if email taken."""
        existing = await self.repo.get_by_email(data.email)
        if existing:
            raise ConflictException(detail="Email already registered")
        hashed = await hash_password(data.password)
        user = await self.repo.create(
            email=data.email, password_hash=hashed, full_name=data.full_name
        )
        return self._generate_tokens(user)

    async def login(self, email: str, password: str) -> TokenResponse:
        """Authenticate user and return tokens."""
        user = await self.repo.get_by_email(email)
        if not user or not await verify_password(password, user.password_hash):
            raise UnauthorizedException(detail="Invalid email or password")
        if not user.is_active:
            raise UnauthorizedException(detail="Account is deactivated")
        return self._generate_tokens(user)

    async def refresh(self, refresh_token: str) -> TokenResponse:
        """Exchange a valid refresh token for new tokens."""
        payload = decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise UnauthorizedException(detail="Invalid token type")
        user_id = int(payload["sub"])
        user = await self.repo.get_by_id(user_id)
        if not user or not user.is_active:
            raise UnauthorizedException(detail="User not found or inactive")
        return self._generate_tokens(user)

    async def update_me(self, user: User, data: UserUpdate) -> User:
        """Update current user's profile."""
        updates = {}
        if data.full_name is not None:
            updates["full_name"] = data.full_name
        if data.password is not None:
            updates["password_hash"] = await hash_password(data.password)
        if updates:
            user = await self.repo.update(user, **updates)
        return user
