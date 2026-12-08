"""Catalog: products table.

Productos vendidos por lotes (unidades por lote y precio del lote en pesos
enteros). Los pedidos siguen guardando `product_id` como referencia sin clave
foránea, y conservan una copia del precio al crearse.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "products",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("lot_units", sa.Integer(), nullable=False),
        sa.Column("lot_price", sa.Integer(), nullable=False),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("lot_units > 0", name=op.f("ck_products_lot_units_positive")),
        sa.CheckConstraint("lot_price > 0", name=op.f("ck_products_lot_price_positive")),
        sa.CheckConstraint(
            "unit IN ('UNIT', 'KG', 'G', 'L', 'ML')",
            name=op.f("ck_products_product_unit"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
    )
    op.create_index(op.f("ix_products_category"), "products", ["category"])


def downgrade() -> None:
    op.drop_index(op.f("ix_products_category"), table_name="products")
    op.drop_table("products")
