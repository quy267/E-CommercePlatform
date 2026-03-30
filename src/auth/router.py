"""Auth API endpoints."""

from fastapi import APIRouter, Depends, Request, status

from src.auth.dependencies import get_current_active_user, get_user_repo
from src.core.rate_limit import limiter
from src.auth.models import User
from src.auth.repository import UserRepository
from src.auth.schemas import (
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
    UserUpdate,
)
from src.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def get_auth_service(repo: UserRepository = Depends(get_user_repo)) -> AuthService:
    """Dependency for AuthService."""
    return AuthService(repo)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("3/minute")
async def register(
    request: Request, data: UserCreate, service: AuthService = Depends(get_auth_service)
):
    """Register a new user account."""
    return await service.register(data)


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
async def login(
    request: Request, data: UserLogin, service: AuthService = Depends(get_auth_service)
):
    """Authenticate and receive access + refresh tokens."""
    return await service.login(data.email, data.password)


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit("10/minute")
async def refresh(
    request: Request, data: RefreshRequest, service: AuthService = Depends(get_auth_service)
):
    """Exchange a refresh token for new tokens."""
    return await service.refresh(data.refresh_token)


@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_active_user)):
    """Get current user profile."""
    return user


@router.put("/me", response_model=UserResponse)
async def update_me(
    data: UserUpdate,
    user: User = Depends(get_current_active_user),
    service: AuthService = Depends(get_auth_service),
):
    """Update current user profile."""
    return await service.update_me(user, data)
