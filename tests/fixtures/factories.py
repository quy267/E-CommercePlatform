"""Factory Boy base factories for test data generation."""

import factory


class BaseFactory(factory.Factory):
    """Base factory class for all test data factories."""

    class Meta:
        abstract = True
