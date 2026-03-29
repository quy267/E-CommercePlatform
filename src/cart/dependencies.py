"""FastAPI dependencies for the cart domain."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.cart.repository import CartRepository
from src.cart.service import CartService
from src.infra.database import get_session
from src.products.repository import ProductRepository


def get_cart_repo(session: AsyncSession = Depends(get_session)) -> CartRepository:
    """Dependency for CartRepository."""
    return CartRepository(session)


def get_product_repo_for_cart(session: AsyncSession = Depends(get_session)) -> ProductRepository:
    """Dependency for ProductRepository (used in cart validation)."""
    return ProductRepository(session)


def get_cart_service(
    cart_repo: CartRepository = Depends(get_cart_repo),
    product_repo: ProductRepository = Depends(get_product_repo_for_cart),
) -> CartService:
    """Dependency for CartService."""
    return CartService(cart_repo, product_repo)
