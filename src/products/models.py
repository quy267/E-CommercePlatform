"""Product and Category SQLAlchemy models."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.engine.interfaces import Dialect
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.infra.database import Base


class TSVectorType(TypeDecorator):
    """Cross-dialect type: TSVECTOR on PostgreSQL, TEXT on others (e.g. SQLite).

    This allows model definition to work in both production (PostgreSQL) and
    test environments (SQLite/aiosqlite) without changing model code.
    """

    impl = Text
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(TSVECTOR())
        return dialect.type_descriptor(Text())


class Category(Base):
    """Product category with optional parent for one-level nesting."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # Relationships
    products: Mapped[list["Product"]] = relationship("Product", back_populates="category")
    children: Mapped[list["Category"]] = relationship("Category")


class Product(Base):
    """Product model with tsvector computed column for full-text search.

    ts_vector is a PostgreSQL computed column (persisted). On SQLite (tests)
    TSVectorType falls back to TEXT and Computed expression is simply stored
    as-is — SQLite does not enforce computed columns, so it will be NULL.
    """

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(280), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # ts_vector: populated by PostgreSQL as a generated column via DDL migration.
    # Declared here as a plain nullable column so SQLAlchemy ORM can read it;
    # the GENERATED ALWAYS AS expression is applied only in the Alembic migration,
    # not in the model, so SQLite (used for tests) can create the table without error.
    ts_vector: Mapped[Any] = mapped_column(TSVectorType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        # GIN index on tsvector — postgresql_using means this index is a no-op on SQLite
        Index("ix_product_ts_vector", "ts_vector", postgresql_using="gin"),
        # Trigram GIN index on name for fuzzy search
        Index(
            "ix_product_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    # Relationships
    category: Mapped["Category"] = relationship("Category", back_populates="products")
