"""Catalog: product lots, content per unit and buyer-facing product info.

- Nueva tabla `product_lots`: un producto puede venderse en varios lotes (N
  unidades a un precio). Los productos que ya existían conservan su lote.
- `products` gana presentación, origen, código de barras, duración,
  almacenamiento y el contenido de cada unidad (`content_amount` en G o ML).
- `products.lot_units` y `products.lot_price` pasan a `product_lots`.
- Los productos de demostración (`prod-demo-*`) quedan inactivos: los pedidos
  que los usaron conservan su copia de precios.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_lots",
        sa.Column("id", sa.String(length=120), nullable=False),
        sa.Column("product_id", sa.String(length=100), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint("units > 0", name=op.f("ck_product_lots_units_positive")),
        sa.CheckConstraint("price > 0", name=op.f("ck_product_lots_price_positive")),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            name=op.f("fk_product_lots_product_id_products"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_lots")),
        sa.UniqueConstraint("product_id", "units", name="uq_product_lots_product_id_units"),
    )
    op.create_index(op.f("ix_product_lots_product_id"), "product_lots", ["product_id"])

    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("presentation", sa.String(length=150), nullable=True))
        batch.add_column(sa.Column("origin", sa.String(length=100), nullable=True))
        batch.add_column(sa.Column("barcode", sa.String(length=32), nullable=True))
        batch.add_column(sa.Column("shelf_life_days", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("storage", sa.Text(), nullable=True))
        batch.add_column(sa.Column("content_amount", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("content_unit", sa.String(length=10), nullable=True))
        batch.create_unique_constraint(op.f("uq_products_barcode"), ["barcode"])

    # Cada producto existente conserva su lote.
    op.execute(
        "INSERT INTO product_lots (id, product_id, units, price, is_active) "
        "SELECT id || '-lote-' || CAST(lot_units AS VARCHAR), id, lot_units, lot_price, "
        "CASE WHEN id LIKE 'prod-demo-%' THEN false ELSE true END FROM products"
    )

    # Antes la unidad era kg/L; ahora la unidad es una pieza y el kg o L es su contenido.
    op.execute(
        "UPDATE products SET "
        "content_amount = CASE unit WHEN 'KG' THEN 1000 WHEN 'L' THEN 1000 "
        "WHEN 'G' THEN 1 WHEN 'ML' THEN 1 ELSE NULL END, "
        "content_unit = CASE unit WHEN 'KG' THEN 'G' WHEN 'G' THEN 'G' "
        "WHEN 'L' THEN 'ML' WHEN 'ML' THEN 'ML' ELSE NULL END"
    )
    op.execute("UPDATE products SET unit = 'UNIT'")
    op.execute("UPDATE products SET is_active = false WHERE id LIKE 'prod-demo-%'")

    with op.batch_alter_table("products") as batch:
        batch.drop_constraint(op.f("ck_products_lot_units_positive"), type_="check")
        batch.drop_constraint(op.f("ck_products_lot_price_positive"), type_="check")
        batch.drop_column("lot_units")
        batch.drop_column("lot_price")
        batch.create_check_constraint(
            op.f("ck_products_content_unit"),
            "content_unit IS NULL OR content_unit IN ('G', 'ML')",
        )
        batch.create_check_constraint(
            op.f("ck_products_content_pair"),
            "(content_amount IS NULL AND content_unit IS NULL) "
            "OR (content_amount IS NOT NULL AND content_unit IS NOT NULL)",
        )
        batch.create_check_constraint(
            op.f("ck_products_content_amount_positive"),
            "content_amount IS NULL OR content_amount > 0",
        )
        batch.create_check_constraint(
            op.f("ck_products_shelf_life_positive"),
            "shelf_life_days IS NULL OR shelf_life_days > 0",
        )


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("lot_units", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("lot_price", sa.Integer(), nullable=True))

    # Se conserva el lote más chico de cada producto.
    op.execute(
        "UPDATE products SET "
        "lot_units = (SELECT MIN(units) FROM product_lots WHERE product_id = products.id), "
        "lot_price = (SELECT price FROM product_lots WHERE product_id = products.id "
        "ORDER BY units LIMIT 1)"
    )
    op.execute("DELETE FROM products WHERE lot_units IS NULL")

    with op.batch_alter_table("products") as batch:
        batch.drop_constraint(op.f("ck_products_shelf_life_positive"), type_="check")
        batch.drop_constraint(op.f("ck_products_content_amount_positive"), type_="check")
        batch.drop_constraint(op.f("ck_products_content_pair"), type_="check")
        batch.drop_constraint(op.f("ck_products_content_unit"), type_="check")
        batch.drop_constraint(op.f("uq_products_barcode"), type_="unique")
        for column in (
            "content_unit", "content_amount", "storage",
            "shelf_life_days", "barcode", "origin", "presentation",
        ):
            batch.drop_column(column)
        batch.alter_column("lot_units", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("lot_price", existing_type=sa.Integer(), nullable=False)
        batch.create_check_constraint(op.f("ck_products_lot_units_positive"), "lot_units > 0")
        batch.create_check_constraint(op.f("ck_products_lot_price_positive"), "lot_price > 0")

    op.drop_index(op.f("ix_product_lots_product_id"), table_name="product_lots")
    op.drop_table("product_lots")
