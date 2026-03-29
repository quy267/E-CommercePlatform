"""Factory Boy base factories for test data generation."""

from decimal import Decimal

import factory

from src.cart.models import Cart, CartItem
from src.orders.models import Order, OrderItem, OrderStatus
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


class CartFactory(BaseFactory):
    """Factory for Cart test objects."""

    class Meta:
        model = Cart

    id = factory.Sequence(lambda n: n + 1)
    user_id = factory.Sequence(lambda n: n + 1)


class CartItemFactory(BaseFactory):
    """Factory for CartItem test objects."""

    class Meta:
        model = CartItem

    id = factory.Sequence(lambda n: n + 1)
    cart_id = factory.Sequence(lambda n: n + 1)
    product_id = factory.Sequence(lambda n: n + 1)
    quantity = 1


class OrderFactory(BaseFactory):
    """Factory for Order test objects."""

    class Meta:
        model = Order

    id = factory.Sequence(lambda n: n + 1)
    user_id = factory.Sequence(lambda n: n + 1)
    status = OrderStatus.PENDING
    total_amount = Decimal("50.00")
    shipping_address = {"street": "1 Main St", "city": "NYC", "country": "US"}


class OrderItemFactory(BaseFactory):
    """Factory for OrderItem test objects."""

    class Meta:
        model = OrderItem

    id = factory.Sequence(lambda n: n + 1)
    order_id = factory.Sequence(lambda n: n + 1)
    product_id = factory.Sequence(lambda n: n + 1)
    quantity = 1
    unit_price = Decimal("25.00")
