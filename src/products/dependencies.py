"""FastAPI dependencies for the products domain."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.infra.database import get_session
from src.products.repository import CategoryRepository, ProductRepository
from src.products.service import CategoryService, ProductService


def get_category_repo(session: AsyncSession = Depends(get_session)) -> CategoryRepository:
    """Dependency for CategoryRepository."""
    return CategoryRepository(session)


def get_product_repo(session: AsyncSession = Depends(get_session)) -> ProductRepository:
    """Dependency for ProductRepository."""
    return ProductRepository(session)


def get_category_service(
    repo: CategoryRepository = Depends(get_category_repo),
) -> CategoryService:
    """Dependency for CategoryService."""
    return CategoryService(repo)


def get_product_service(
    repo: ProductRepository = Depends(get_product_repo),
    category_repo: CategoryRepository = Depends(get_category_repo),
) -> ProductService:
    """Dependency for ProductService."""
    return ProductService(repo, category_repo)
