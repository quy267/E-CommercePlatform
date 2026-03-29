"""Factory Boy base factories for test data generation."""

from decimal import Decimal

import factory

from src.products.models import Category, Product


class BaseFactory(factory.Factory):
    """Base factory class for all test data factories."""

    class Meta:
        abstract = True


class CategoryFactory(BaseFactory):
    """Factory for Category test objects."""

    class Meta:
        model = Category

    id = factory.Sequence(lambda n: n + 1)
    name = factory.Sequence(lambda n: f"Category {n}")
    slug = factory.Sequence(lambda n: f"category-{n}")
    parent_id = None


class ProductFactory(BaseFactory):
    """Factory for Product test objects."""

    class Meta:
        model = Product

    id = factory.Sequence(lambda n: n + 1)
    name = factory.Sequence(lambda n: f"Product {n}")
    slug = factory.Sequence(lambda n: f"product-{n}")
    description = "A test product description."
    price = Decimal("9.99")
    category_id = 1
    is_active = True
    ts_vector = None
