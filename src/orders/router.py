"""Orders API endpoints."""

from fastapi import APIRouter, Depends, Query, status

from src.auth.dependencies import get_current_active_user, require_admin
from src.auth.models import User, UserRole
from src.orders.dependencies import get_order_service
from src.orders.schemas import (
    CreateOrderRequest,
    OrderDetailResponse,
    OrderListResponse,
    UpdateOrderStatusRequest,
)
from src.orders.service import OrderService

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    data: CreateOrderRequest,
    user: User = Depends(get_current_active_user),
    service: OrderService = Depends(get_order_service),
) -> OrderDetailResponse:
    """Create an order from the current user's cart."""
    return await service.create_order(
        user.id, data, user_email=user.email, user_name=user.full_name or ""
    )


@router.get("", response_model=OrderListResponse)
async def list_orders(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_active_user),
    service: OrderService = Depends(get_order_service),
) -> OrderListResponse:
    """List orders. Admins see all orders; customers see only their own."""
    is_admin = user.role == UserRole.ADMIN
    return await service.list_orders(user.id, is_admin=is_admin, skip=skip, limit=limit)


@router.get("/{order_id}", response_model=OrderDetailResponse)
async def get_order(
    order_id: int,
    user: User = Depends(get_current_active_user),
    service: OrderService = Depends(get_order_service),
) -> OrderDetailResponse:
    """Get order detail. Owner or admin only."""
    is_admin = user.role == UserRole.ADMIN
    return await service.get_order(user.id, order_id, is_admin=is_admin)


@router.put(
    "/{order_id}/status",
    response_model=OrderDetailResponse,
    dependencies=[Depends(require_admin)],
)
async def update_order_status(
    order_id: int,
    data: UpdateOrderStatusRequest,
    service: OrderService = Depends(get_order_service),
) -> OrderDetailResponse:
    """Update order status (admin only). Validates allowed transitions."""
    return await service.update_status(order_id, data.status)


@router.post("/{order_id}/cancel", response_model=OrderDetailResponse)
async def cancel_order(
    order_id: int,
    user: User = Depends(get_current_active_user),
    service: OrderService = Depends(get_order_service),
) -> OrderDetailResponse:
    """Cancel a pending order. Owner only."""
    return await service.cancel_order(user.id, order_id)
