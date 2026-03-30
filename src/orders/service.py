"""Order business logic: creation from cart, status transitions, ownership checks."""

import logging
from decimal import Decimal

from src.cart.service import CartService
from src.core.exceptions import BadRequestException, ForbiddenException, NotFoundException
from src.inventory.service import InventoryService
from src.notifications.tasks import send_order_confirmation, send_shipping_notification
from src.orders.models import Order, OrderItem, OrderStatus
from src.orders.repository import OrderRepository
from src.orders.schemas import (
    CreateOrderRequest,
    OrderDetailResponse,
    OrderItemResponse,
    OrderListResponse,
    OrderResponse,
)

logger = logging.getLogger(__name__)

# Valid status transitions: key → set of allowed next states
VALID_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.PAID, OrderStatus.CANCELLED},
    OrderStatus.PAID: {OrderStatus.SHIPPED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


class OrderService:
    """Service for order creation, retrieval, and lifecycle management."""

    def __init__(
        self,
        order_repo: OrderRepository,
        cart_service: CartService,
        inventory_service: InventoryService | None = None,
    ) -> None:
        self.order_repo = order_repo
        self.cart_service = cart_service
        self.inventory_service = inventory_service

    # ------------------------------------------------------------------
    # Schema builders
    # ------------------------------------------------------------------

    def _build_item_response(self, item: OrderItem) -> OrderItemResponse:
        return OrderItemResponse(
            id=item.id,
            product_id=item.product_id,
            product_name=item.product.name if item.product else f"Product {item.product_id}",
            quantity=item.quantity,
            unit_price=item.unit_price,
            subtotal=item.unit_price * item.quantity,
        )

    def _build_detail_response(self, order: Order) -> OrderDetailResponse:
        return OrderDetailResponse(
            id=order.id,
            status=order.status,
            total_amount=order.total_amount,
            shipping_address=order.shipping_address,
            items=[self._build_item_response(i) for i in order.items],
            created_at=order.created_at,
            updated_at=order.updated_at,
        )

    def _build_summary_response(self, order: Order) -> OrderResponse:
        return OrderResponse(
            id=order.id,
            status=order.status,
            total_amount=order.total_amount,
            item_count=len(order.items) if order.items else 0,
            created_at=order.created_at,
        )

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    async def create_order(
        self, user_id: int, data: CreateOrderRequest, *, user_email: str = "", user_name: str = ""
    ) -> OrderDetailResponse:
        """Create order from the user's cart. Snapshots prices, reserves stock, clears cart."""
        cart_items = await self.cart_service.get_cart_items_for_order_locked(user_id)
        if not cart_items:
            raise BadRequestException(detail="Cannot create order from an empty cart")

        items_data: list[dict] = []
        total = Decimal("0.00")
        for item in cart_items:
            product = item.product
            if product is None:
                raise NotFoundException(detail=f"Product {item.product_id} not found")
            if not product.is_active:
                raise BadRequestException(
                    detail=f"Product '{product.name}' is no longer available"
                )
            unit_price = product.price
            subtotal = unit_price * item.quantity
            total += subtotal
            items_data.append(
                {
                    "product_id": item.product_id,
                    "quantity": item.quantity,
                    "unit_price": unit_price,
                }
            )

        # Reserve inventory for each item
        if self.inventory_service:
            for item_data in items_data:
                try:
                    await self.inventory_service.reserve_stock(
                        item_data["product_id"], item_data["quantity"]
                    )
                except Exception:
                    logger.warning(
                        "Stock reservation skipped for product %s (no inventory record)",
                        item_data["product_id"],
                    )

        shipping = data.shipping_address.model_dump()
        order = await self.order_repo.create_order(
            user_id=user_id,
            total_amount=total,
            shipping_address=shipping,
            items_data=items_data,
        )

        # Clear cart after order is persisted
        await self.cart_service.clear_cart(user_id)

        # Dispatch order confirmation email
        if user_email:
            try:
                send_order_confirmation.delay(
                    str(order.id), user_email, user_name, str(total)
                )
            except Exception:
                logger.warning("Failed to dispatch order confirmation for order %s", order.id)

        return self._build_detail_response(order)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_order(self, user_id: int, order_id: int, *, is_admin: bool) -> OrderDetailResponse:
        """Fetch order detail. Owner or admin only."""
        order = await self.order_repo.get_by_id(order_id)
        if order is None:
            raise NotFoundException(detail=f"Order {order_id} not found")
        if not is_admin and order.user_id != user_id:
            raise ForbiddenException(detail="Access denied")
        return self._build_detail_response(order)

    async def list_orders(
        self, user_id: int, *, is_admin: bool, skip: int = 0, limit: int = 20
    ) -> OrderListResponse:
        """List orders. Admin sees all; customer sees own."""
        if is_admin:
            orders, total = await self.order_repo.list_all(skip=skip, limit=limit)
        else:
            orders, total = await self.order_repo.list_by_user(user_id, skip=skip, limit=limit)

        return OrderListResponse(
            items=[self._build_summary_response(o) for o in orders],
            total=total,
            skip=skip,
            limit=limit,
        )

    # ------------------------------------------------------------------
    # Status transitions
    # ------------------------------------------------------------------

    async def update_status(
        self, order_id: int, new_status: OrderStatus, *, user_email: str = "", user_name: str = ""
    ) -> OrderDetailResponse:
        """Admin: update order status; validates transition."""
        if new_status == OrderStatus.PAID:
            raise BadRequestException(
                detail="Orders can only be marked PAID via payment webhook"
            )
        order = await self.order_repo.get_by_id(order_id)
        if order is None:
            raise NotFoundException(detail=f"Order {order_id} not found")
        self._validate_transition(order.status, new_status)
        updated = await self.order_repo.update_status(order, new_status)

        # Dispatch shipping notification (user info passed from caller)
        if new_status == OrderStatus.SHIPPED and user_email:
            try:
                send_shipping_notification.delay(str(order.id), user_email, user_name)
            except Exception:
                logger.warning("Failed to dispatch shipping notification for order %s", order.id)

        return self._build_detail_response(updated)

    async def cancel_order(self, user_id: int, order_id: int) -> OrderDetailResponse:
        """Customer cancels their own pending order. Releases reserved inventory."""
        order = await self.order_repo.get_by_id(order_id)
        if order is None:
            raise NotFoundException(detail=f"Order {order_id} not found")
        if order.user_id != user_id:
            raise ForbiddenException(detail="Access denied")
        self._validate_transition(order.status, OrderStatus.CANCELLED)

        # Release reserved inventory
        if self.inventory_service and order.items:
            for item in order.items:
                try:
                    await self.inventory_service.release_reservation(
                        item.product_id, item.quantity
                    )
                except Exception:
                    logger.warning(
                        "Inventory release skipped for product %s", item.product_id
                    )

        updated = await self.order_repo.update_status(order, OrderStatus.CANCELLED)
        return self._build_detail_response(updated)

    def _validate_transition(self, current: OrderStatus, target: OrderStatus) -> None:
        """Raise BadRequestException if transition is not allowed."""
        allowed = VALID_TRANSITIONS.get(current, set())
        if target not in allowed:
            raise BadRequestException(
                detail=f"Cannot transition order from '{current}' to '{target}'"
            )
