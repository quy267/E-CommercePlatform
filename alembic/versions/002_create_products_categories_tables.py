"""Create products and categories tables.

Revision ID: 002
Revises: 001
Create Date: 2026-03-29
"""

import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable pg_trgm extension for fuzzy search (PostgreSQL only)
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "categories",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), unique=True, nullable=False),
        sa.Column("slug", sa.String(120), unique=True, nullable=False),
        sa.Column("parent_id", sa.Integer, sa.ForeignKey("categories.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("ix_categories_slug", "categories", ["slug"])
    op.create_index("ix_categories_parent_id", "categories", ["parent_id"])

    # Create products table without ts_vector first (plain columns only)
    op.create_table(
        "products",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(280), unique=True, nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("category_id", sa.Integer, sa.ForeignKey("categories.id"), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("ts_vector", sa.Text, nullable=True),  # placeholder; altered below
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("ix_products_name", "products", ["name"])
    op.create_index("ix_products_slug", "products", ["slug"])
    op.create_index("ix_products_category_id", "products", ["category_id"])

    # Alter ts_vector to a proper tsvector generated column (PostgreSQL DDL)
    op.execute("ALTER TABLE products DROP COLUMN ts_vector")
    op.execute(
        "ALTER TABLE products ADD COLUMN ts_vector tsvector "
        "GENERATED ALWAYS AS (to_tsvector('english', name || ' ' || coalesce(description, ''))) STORED"
    )

    # GIN index on tsvector for fast full-text search
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_product_ts_vector ON products USING gin(ts_vector)"
    )
    # Trigram GIN index on name for fuzzy matching
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_product_name_trgm ON products USING gin(name gin_trgm_ops)"
    )


def downgrade() -> None:
    op.drop_index("ix_product_name_trgm", table_name="products")
    op.drop_index("ix_product_ts_vector", table_name="products")
    op.drop_index("ix_products_category_id", table_name="products")
    op.drop_index("ix_products_slug", table_name="products")
    op.drop_index("ix_products_name", table_name="products")
    op.drop_table("products")
    op.drop_index("ix_categories_parent_id", table_name="categories")
    op.drop_index("ix_categories_slug", table_name="categories")
    op.drop_table("categories")
