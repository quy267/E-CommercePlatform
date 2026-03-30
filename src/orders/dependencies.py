"""FastAPI dependencies for the orders domain."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.cart.dependencies import get_cart_repo, get_product_repo_for_cart
from src.cart.repository import CartRepository
from src.cart.service import CartService
from src.infra.database import get_session
from src.inventory.dependencies import get_inventory_service
from src.inventory.service import InventoryService
from src.orders.repository import OrderRepository
from src.orders.service import OrderService
from src.products.repository import ProductRepository


def get_order_repo(session: AsyncSession = Depends(get_session)) -> OrderRepository:
    """Dependency for OrderRepository."""
    return OrderRepository(session)


def get_cart_service_for_orders(
    cart_repo: CartRepository = Depends(get_cart_repo),
    product_repo: ProductRepository = Depends(get_product_repo_for_cart),
) -> CartService:
    """Dependency for CartService (injected into OrderService)."""
    return CartService(cart_repo, product_repo)


def get_order_service(
    order_repo: OrderRepository = Depends(get_order_repo),
    cart_service: CartService = Depends(get_cart_service_for_orders),
    inventory_service: InventoryService = Depends(get_inventory_service),
) -> OrderService:
    """Dependency for OrderService."""
    return OrderService(order_repo, cart_service, inventory_service)
