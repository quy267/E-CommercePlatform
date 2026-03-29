"""Products and Categories API endpoints."""

from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status

from src.auth.dependencies import require_admin
from src.products.dependencies import get_category_service, get_product_service
from src.products.schemas import (
    CategoryCreate,
    CategoryResponse,
    ProductCreate,
    ProductListResponse,
    ProductResponse,
    ProductSearchParams,
    ProductUpdate,
)
from src.products.service import CategoryService, ProductService

router = APIRouter(tags=["products"])


# ---------------------------------------------------------------------------
# Category endpoints
# ---------------------------------------------------------------------------


@router.get("/categories", response_model=list[CategoryResponse])
async def list_categories(
    service: CategoryService = Depends(get_category_service),
) -> list[CategoryResponse]:
    """List all categories (public)."""
    categories = await service.list_categories()
    return categories


@router.post(
    "/categories",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def create_category(
    data: CategoryCreate,
    service: CategoryService = Depends(get_category_service),
) -> CategoryResponse:
    """Create a new category (admin only)."""
    return await service.create_category(data)


@router.get("/categories/{category_id}/products", response_model=ProductListResponse)
async def get_category_products(
    category_id: int,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    service: ProductService = Depends(get_product_service),
) -> ProductListResponse:
    """List products in a category (public)."""
    items, total = await service.get_products_by_category(category_id, skip=skip, limit=limit)
    return ProductListResponse(items=items, total=total, skip=skip, limit=limit)


# ---------------------------------------------------------------------------
# Product endpoints
# ---------------------------------------------------------------------------


@router.get("/products", response_model=ProductListResponse)
async def list_products(
    q: str | None = Query(default=None, description="Search query"),
    category_id: int | None = Query(default=None),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    service: ProductService = Depends(get_product_service),
) -> ProductListResponse:
    """List products with optional filtering and search (public)."""
    params = ProductSearchParams(
        q=q,
        category_id=category_id,
        min_price=min_price,
        max_price=max_price,
        skip=skip,
        limit=limit,
    )
    items, total = await service.list_products(params)
    return ProductListResponse(items=items, total=total, skip=skip, limit=limit)


@router.get("/products/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: int,
    service: ProductService = Depends(get_product_service),
) -> ProductResponse:
    """Get product detail by ID (public)."""
    return await service.get_product(product_id)


@router.post(
    "/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def create_product(
    data: ProductCreate,
    service: ProductService = Depends(get_product_service),
) -> ProductResponse:
    """Create a product (admin only)."""
    return await service.create_product(data)


@router.put(
    "/products/{product_id}",
    response_model=ProductResponse,
    dependencies=[Depends(require_admin)],
)
async def update_product(
    product_id: int,
    data: ProductUpdate,
    service: ProductService = Depends(get_product_service),
) -> ProductResponse:
    """Update a product (admin only)."""
    return await service.update_product(product_id, data)


@router.delete(
    "/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
)
async def delete_product(
    product_id: int,
    service: ProductService = Depends(get_product_service),
) -> None:
    """Delete a product (admin only)."""
    await service.delete_product(product_id)
