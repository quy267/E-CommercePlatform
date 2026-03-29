"""Unit tests for ProductService and CategoryService."""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.exceptions import BadRequestException, ConflictException, NotFoundException
from src.products.models import Category, Product
from src.products.schemas import (
    CategoryCreate,
    ProductCreate,
    ProductSearchParams,
    ProductUpdate,
)
from src.products.service import CategoryService, ProductService, _slugify


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_category(**overrides) -> Category:
    defaults = {"id": 1, "name": "Electronics", "slug": "electronics", "parent_id": None}
    defaults.update(overrides)
    obj = MagicMock(spec=Category)
    for k, v in defaults.items():
        setattr(obj, k, v)
    return obj


def _make_product(**overrides) -> Product:
    defaults = {
        "id": 1,
        "name": "Laptop Pro",
        "slug": "laptop-pro",
        "description": "A great laptop",
        "price": Decimal("999.99"),
        "category_id": 1,
        "is_active": True,
    }
    defaults.update(overrides)
    obj = MagicMock(spec=Product)
    for k, v in defaults.items():
        setattr(obj, k, v)
    return obj


# ---------------------------------------------------------------------------
# _slugify utility
# ---------------------------------------------------------------------------


def test_slugify_basic():
    assert _slugify("Hello World") == "hello-world"


def test_slugify_special_chars():
    assert _slugify("Laptop & Accessories!") == "laptop-accessories"


def test_slugify_unicode():
    assert _slugify("Café Latte") == "cafe-latte"


def test_slugify_multiple_separators():
    assert _slugify("  foo   bar  ") == "foo-bar"


# ---------------------------------------------------------------------------
# CategoryService fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_cat_repo():
    return AsyncMock()


@pytest.fixture
def cat_service(mock_cat_repo):
    return CategoryService(mock_cat_repo)


# ---------------------------------------------------------------------------
# CategoryService tests
# ---------------------------------------------------------------------------


async def test_list_categories(cat_service, mock_cat_repo):
    """list_categories delegates to repo.get_all."""
    cats = [_make_category()]
    mock_cat_repo.get_all.return_value = cats
    result = await cat_service.list_categories()
    assert result == cats
    mock_cat_repo.get_all.assert_called_once()


async def test_get_category_found(cat_service, mock_cat_repo):
    cat = _make_category()
    mock_cat_repo.get_by_id.return_value = cat
    result = await cat_service.get_category(1)
    assert result == cat


async def test_get_category_not_found(cat_service, mock_cat_repo):
    mock_cat_repo.get_by_id.return_value = None
    with pytest.raises(NotFoundException):
        await cat_service.get_category(99)


async def test_create_category_success(cat_service, mock_cat_repo):
    mock_cat_repo.get_by_name.return_value = None
    mock_cat_repo.get_by_slug.return_value = None
    created = _make_category(name="Phones", slug="phones")
    mock_cat_repo.create.return_value = created

    data = CategoryCreate(name="Phones")
    result = await cat_service.create_category(data)
    assert result == created
    mock_cat_repo.create.assert_called_once_with(name="Phones", slug="phones", parent_id=None)


async def test_create_category_duplicate_name(cat_service, mock_cat_repo):
    mock_cat_repo.get_by_name.return_value = _make_category()
    with pytest.raises(ConflictException, match="already exists"):
        await cat_service.create_category(CategoryCreate(name="Electronics"))


async def test_create_category_invalid_parent(cat_service, mock_cat_repo):
    mock_cat_repo.get_by_name.return_value = None
    mock_cat_repo.get_by_id.return_value = None  # parent lookup fails
    with pytest.raises(NotFoundException, match="Parent category"):
        await cat_service.create_category(CategoryCreate(name="Sub", parent_id=999))


async def test_create_category_slug_collision(cat_service, mock_cat_repo):
    """Slug collision resolves with numeric suffix."""
    mock_cat_repo.get_by_name.return_value = None
    existing_slug = _make_category(id=99, slug="phones")
    # First slug lookup returns collision, second returns None
    mock_cat_repo.get_by_slug.side_effect = [existing_slug, None]
    created = _make_category(name="Phones", slug="phones-1")
    mock_cat_repo.create.return_value = created

    data = CategoryCreate(name="Phones")
    result = await cat_service.create_category(data)
    assert result == created
    mock_cat_repo.create.assert_called_once_with(name="Phones", slug="phones-1", parent_id=None)


# ---------------------------------------------------------------------------
# ProductService fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_prod_repo():
    return AsyncMock()


@pytest.fixture
def mock_cat_repo2():
    return AsyncMock()


@pytest.fixture
def prod_service(mock_prod_repo, mock_cat_repo2):
    return ProductService(mock_prod_repo, mock_cat_repo2)


# ---------------------------------------------------------------------------
# ProductService tests
# ---------------------------------------------------------------------------


async def test_list_products(prod_service, mock_prod_repo, mock_cat_repo2):
    products = [_make_product()]
    mock_prod_repo.list_products.return_value = (products, 1)
    params = ProductSearchParams()
    items, total = await prod_service.list_products(params)
    assert items == products
    assert total == 1


async def test_get_product_found(prod_service, mock_prod_repo):
    product = _make_product()
    mock_prod_repo.get_by_id.return_value = product
    result = await prod_service.get_product(1)
    assert result == product


async def test_get_product_not_found(prod_service, mock_prod_repo):
    mock_prod_repo.get_by_id.return_value = None
    with pytest.raises(NotFoundException):
        await prod_service.get_product(999)


async def test_create_product_success(prod_service, mock_prod_repo, mock_cat_repo2):
    mock_cat_repo2.get_by_id.return_value = _make_category()
    mock_prod_repo.get_by_slug.return_value = None
    created = _make_product()
    mock_prod_repo.create.return_value = created

    data = ProductCreate(
        name="Laptop Pro",
        description="Great laptop",
        price=Decimal("999.99"),
        category_id=1,
    )
    result = await prod_service.create_product(data)
    assert result == created
    mock_prod_repo.create.assert_called_once_with(
        name="Laptop Pro",
        slug="laptop-pro",
        description="Great laptop",
        price=Decimal("999.99"),
        category_id=1,
    )


async def test_create_product_invalid_category(prod_service, mock_prod_repo, mock_cat_repo2):
    mock_cat_repo2.get_by_id.return_value = None
    with pytest.raises(NotFoundException, match="Category"):
        await prod_service.create_product(
            ProductCreate(name="X", price=Decimal("1.00"), category_id=99)
        )


async def test_create_product_slug_collision(prod_service, mock_prod_repo, mock_cat_repo2):
    """Slug collision appends numeric suffix."""
    mock_cat_repo2.get_by_id.return_value = _make_category()
    existing = _make_product(id=5, slug="laptop-pro")
    mock_prod_repo.get_by_slug.side_effect = [existing, None]
    created = _make_product(slug="laptop-pro-1")
    mock_prod_repo.create.return_value = created

    data = ProductCreate(name="Laptop Pro", price=Decimal("500.00"), category_id=1)
    result = await prod_service.create_product(data)
    assert result == created
    call_kwargs = mock_prod_repo.create.call_args[1]
    assert call_kwargs["slug"] == "laptop-pro-1"


async def test_update_product_name_regenerates_slug(prod_service, mock_prod_repo, mock_cat_repo2):
    product = _make_product(id=1, name="Old Name", slug="old-name")
    mock_prod_repo.get_by_id.return_value = product
    mock_prod_repo.get_by_slug.return_value = None
    mock_prod_repo.update.return_value = product

    data = ProductUpdate(name="New Name")
    await prod_service.update_product(1, data)

    call_kwargs = mock_prod_repo.update.call_args[1]
    assert call_kwargs["name"] == "New Name"
    assert call_kwargs["slug"] == "new-name"


async def test_update_product_price(prod_service, mock_prod_repo, mock_cat_repo2):
    product = _make_product(id=1)
    mock_prod_repo.get_by_id.return_value = product
    mock_prod_repo.update.return_value = product

    data = ProductUpdate(price=Decimal("199.99"))
    await prod_service.update_product(1, data)

    call_kwargs = mock_prod_repo.update.call_args[1]
    assert call_kwargs["price"] == Decimal("199.99")


async def test_update_product_invalid_category(prod_service, mock_prod_repo, mock_cat_repo2):
    product = _make_product(id=1)
    mock_prod_repo.get_by_id.return_value = product
    mock_cat_repo2.get_by_id.return_value = None

    with pytest.raises(NotFoundException, match="Category"):
        await prod_service.update_product(1, ProductUpdate(category_id=99))


async def test_update_product_not_found(prod_service, mock_prod_repo):
    mock_prod_repo.get_by_id.return_value = None
    with pytest.raises(NotFoundException):
        await prod_service.update_product(999, ProductUpdate(is_active=False))


async def test_delete_product_success(prod_service, mock_prod_repo):
    product = _make_product(id=1)
    mock_prod_repo.get_by_id.return_value = product
    await prod_service.delete_product(1)
    mock_prod_repo.delete.assert_called_once_with(product)


async def test_delete_product_not_found(prod_service, mock_prod_repo):
    mock_prod_repo.get_by_id.return_value = None
    with pytest.raises(NotFoundException):
        await prod_service.delete_product(999)


async def test_get_products_by_category(prod_service, mock_prod_repo, mock_cat_repo2):
    mock_cat_repo2.get_by_id.return_value = _make_category()
    products = [_make_product()]
    mock_prod_repo.get_by_category.return_value = (products, 1)

    items, total = await prod_service.get_products_by_category(1)
    assert items == products
    assert total == 1


async def test_get_products_by_invalid_category(prod_service, mock_prod_repo, mock_cat_repo2):
    mock_cat_repo2.get_by_id.return_value = None
    with pytest.raises(NotFoundException, match="Category"):
        await prod_service.get_products_by_category(99)


async def test_create_product_empty_slug_raises(prod_service, mock_prod_repo, mock_cat_repo2):
    """Name that produces empty slug raises BadRequestException."""
    mock_cat_repo2.get_by_id.return_value = _make_category()
    # Name with only special characters produces empty slug
    with pytest.raises(BadRequestException, match="empty slug"):
        await prod_service.create_product(
            ProductCreate(name="---", price=Decimal("1.00"), category_id=1)
        )
