"""Product and Category data access layer."""

from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.products.models import Category, Product


class CategoryRepository:
    """Async repository for Category CRUD operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_all(self) -> list[Category]:
        """Fetch all categories."""
        stmt = select(Category).order_by(Category.name)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, category_id: int) -> Category | None:
        """Fetch category by primary key."""
        stmt = select(Category).where(Category.id == category_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_slug(self, slug: str) -> Category | None:
        """Fetch category by slug."""
        stmt = select(Category).where(Category.slug == slug)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_name(self, name: str) -> Category | None:
        """Fetch category by exact name."""
        stmt = select(Category).where(Category.name == name)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def create(self, name: str, slug: str, parent_id: int | None = None) -> Category:
        """Create a new category."""
        category = Category(name=name, slug=slug, parent_id=parent_id)
        self.session.add(category)
        await self.session.flush()
        await self.session.refresh(category)
        return category


class ProductRepository:
    """Async repository for Product CRUD with filtering and search."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _base_stmt(self):
        """Base select with category eagerly loaded."""
        return select(Product).options(selectinload(Product.category))

    async def get_by_id(self, product_id: int) -> Product | None:
        """Fetch product by primary key with category loaded."""
        stmt = self._base_stmt().where(Product.id == product_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_slug(self, slug: str) -> Product | None:
        """Fetch product by slug."""
        stmt = self._base_stmt().where(Product.slug == slug)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_products(
        self,
        *,
        category_id: int | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        q: str | None = None,
        is_active: bool | None = True,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[Product], int]:
        """List products with filters and pagination. Returns (items, total)."""
        filters = self._build_filters(
            category_id=category_id,
            min_price=min_price,
            max_price=max_price,
            q=q,
            is_active=is_active,
        )

        # Count query
        count_stmt = select(func.count()).select_from(Product)
        if filters:
            count_stmt = count_stmt.where(*filters)
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar_one()

        # Data query
        stmt = self._base_stmt()
        if filters:
            stmt = stmt.where(*filters)
        stmt = stmt.order_by(Product.created_at.desc()).offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        items = list(result.scalars().all())

        return items, total

    def _build_filters(
        self,
        *,
        category_id: int | None,
        min_price: Decimal | None,
        max_price: Decimal | None,
        q: str | None,
        is_active: bool | None,
    ) -> list:
        """Build SQLAlchemy filter conditions."""
        filters = []
        if is_active is not None:
            filters.append(Product.is_active == is_active)
        if category_id is not None:
            filters.append(Product.category_id == category_id)
        if min_price is not None:
            filters.append(Product.price >= min_price)
        if max_price is not None:
            filters.append(Product.price <= max_price)
        if q:
            # ILIKE search works on both SQLite (tests) and PostgreSQL
            # On PostgreSQL, tsvector/GIN index is the primary FTS path but
            # ILIKE is a safe cross-dialect fallback kept here for test compat.
            term = f"%{q}%"
            filters.append(
                or_(
                    Product.name.ilike(term),
                    Product.description.ilike(term),
                )
            )
        return filters

    async def create(
        self,
        name: str,
        slug: str,
        description: str,
        price: Decimal,
        category_id: int,
    ) -> Product:
        """Create a new product."""
        product = Product(
            name=name,
            slug=slug,
            description=description,
            price=price,
            category_id=category_id,
        )
        self.session.add(product)
        await self.session.flush()
        await self.session.refresh(product)
        # Reload with relationships
        return await self.get_by_id(product.id)  # type: ignore[return-value]

    async def update(self, product: Product, **fields) -> Product:
        """Update product fields."""
        for key, value in fields.items():
            if value is not None:
                setattr(product, key, value)
        await self.session.flush()
        await self.session.refresh(product)
        return product

    async def delete(self, product: Product) -> None:
        """Hard-delete a product."""
        await self.session.delete(product)
        await self.session.flush()

    async def get_by_category(
        self, category_id: int, *, skip: int = 0, limit: int = 20
    ) -> tuple[list[Product], int]:
        """Get products by category with pagination."""
        return await self.list_products(
            category_id=category_id, skip=skip, limit=limit
        )
