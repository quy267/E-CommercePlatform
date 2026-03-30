"""Product and Category business logic."""

import re
import unicodedata

from src.core.exceptions import BadRequestException, ConflictException, NotFoundException
from src.products.models import Category, Product
from src.products.repository import CategoryRepository, ProductRepository
from src.products.schemas import (
    CategoryCreate,
    ProductCreate,
    ProductUpdate,
    ProductSearchParams,
)


def _slugify(text: str) -> str:
    """Convert text to URL-safe slug (lowercase, alphanumeric, hyphens)."""
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = text.strip("-")
    return text


class CategoryService:
    """Service for category management."""

    def __init__(self, repo: CategoryRepository) -> None:
        self.repo = repo

    async def list_categories(self) -> list[Category]:
        """Return all categories."""
        return await self.repo.get_all()

    async def get_category(self, category_id: int) -> Category:
        """Get category by ID or raise NotFoundException."""
        category = await self.repo.get_by_id(category_id)
        if not category:
            raise NotFoundException(detail=f"Category {category_id} not found")
        return category

    async def create_category(self, data: CategoryCreate) -> Category:
        """Create a new category with a unique slug."""
        existing = await self.repo.get_by_name(data.name)
        if existing:
            raise ConflictException(detail=f"Category '{data.name}' already exists")

        if data.parent_id is not None:
            parent = await self.repo.get_by_id(data.parent_id)
            if not parent:
                raise NotFoundException(detail=f"Parent category {data.parent_id} not found")

        slug = await self._unique_slug(data.name)
        return await self.repo.create(name=data.name, slug=slug, parent_id=data.parent_id)

    async def _unique_slug(self, name: str, exclude_id: int | None = None) -> str:
        """Generate a unique slug; append numeric suffix on collision."""
        base = _slugify(name)
        slug = base
        for counter in range(1, 101):
            existing = await self.repo.get_by_slug(slug)
            if existing is None or (exclude_id is not None and existing.id == exclude_id):
                return slug
            slug = f"{base}-{counter}"
        raise BadRequestException(detail="Unable to generate unique slug — too many collisions")


class ProductService:
    """Service for product management and search."""

    def __init__(self, repo: ProductRepository, category_repo: CategoryRepository) -> None:
        self.repo = repo
        self.category_repo = category_repo

    async def list_products(self, params: ProductSearchParams) -> tuple[list[Product], int]:
        """List products with filters and pagination."""
        return await self.repo.list_products(
            category_id=params.category_id,
            min_price=params.min_price,
            max_price=params.max_price,
            q=params.q,
            skip=params.skip,
            limit=params.limit,
        )

    async def get_product(self, product_id: int) -> Product:
        """Get product by ID or raise NotFoundException."""
        product = await self.repo.get_by_id(product_id)
        if not product:
            raise NotFoundException(detail=f"Product {product_id} not found")
        return product

    async def create_product(self, data: ProductCreate) -> Product:
        """Create a product; validates category existence and slug uniqueness."""
        await self._validate_category(data.category_id)
        slug = await self._unique_slug(data.name)
        return await self.repo.create(
            name=data.name,
            slug=slug,
            description=data.description,
            price=data.price,
            category_id=data.category_id,
        )

    async def update_product(self, product_id: int, data: ProductUpdate) -> Product:
        """Update product fields. Validates new category_id if provided."""
        product = await self.get_product(product_id)

        if data.category_id is not None:
            await self._validate_category(data.category_id)

        updates: dict = {}
        if data.name is not None:
            updates["name"] = data.name
            # Re-generate slug if name changed
            updates["slug"] = await self._unique_slug(data.name, exclude_id=product_id)
        if data.description is not None:
            updates["description"] = data.description
        if data.price is not None:
            updates["price"] = data.price
        if data.category_id is not None:
            updates["category_id"] = data.category_id
        if data.is_active is not None:
            updates["is_active"] = data.is_active

        if updates:
            product = await self.repo.update(product, **updates)
        return product

    async def delete_product(self, product_id: int) -> None:
        """Hard-delete a product."""
        product = await self.get_product(product_id)
        await self.repo.delete(product)

    async def get_products_by_category(
        self, category_id: int, skip: int = 0, limit: int = 20
    ) -> tuple[list[Product], int]:
        """Get products belonging to a category."""
        await self._validate_category(category_id)
        return await self.repo.get_by_category(category_id, skip=skip, limit=limit)

    async def _validate_category(self, category_id: int) -> None:
        """Raise NotFoundException if category does not exist."""
        category = await self.category_repo.get_by_id(category_id)
        if not category:
            raise NotFoundException(detail=f"Category {category_id} not found")

    async def _unique_slug(self, name: str, exclude_id: int | None = None) -> str:
        """Generate a unique product slug; append suffix on collision."""
        base = _slugify(name)
        if not base:
            raise BadRequestException(detail="Product name produces an empty slug")
        slug = base
        for counter in range(1, 101):
            existing = await self.repo.get_by_slug(slug)
            if existing is None or (exclude_id is not None and existing.id == exclude_id):
                return slug
            slug = f"{base}-{counter}"
        raise BadRequestException(detail="Unable to generate unique slug — too many collisions")
