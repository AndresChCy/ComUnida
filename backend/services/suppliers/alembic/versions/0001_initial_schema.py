"""initial schema: suppliers, catalog_products, lot_offers, purchase_requests, purchase_request_items

Este servicio tiene su propia base de datos. `purchase_requests.source_order_id`
es una referencia lógica a un pedido de otro microservicio (UUID sin clave
foránea). Los importes son NUMERIC (nunca float).

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- suppliers -----------------------------------------------------------
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("rut", sa.String(length=20), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("address", sa.String(length=300), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suppliers")),
    )
    op.create_index(op.f("ix_suppliers_name"), "suppliers", ["name"])

    # --- catalog_products ----------------------------------------------------
    op.create_table(
        "catalog_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["supplier_id"], ["suppliers.id"],
            name=op.f("fk_catalog_products_supplier_id_suppliers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_products")),
    )
    op.create_index(op.f("ix_catalog_products_supplier_id"), "catalog_products", ["supplier_id"])
    op.create_index(op.f("ix_catalog_products_category"), "catalog_products", ["category"])

    # --- lot_offers ----------------------------------------------------------
    op.create_table(
        "lot_offers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=50), nullable=False),
        sa.Column("unit_content", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("content_unit", sa.String(length=20), nullable=True),
        sa.Column("total_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="CLP", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_lot_offers_quantity_positive")),
        sa.CheckConstraint("total_price >= 0", name=op.f("ck_lot_offers_total_price_non_negative")),
        sa.CheckConstraint(
            "unit_content IS NULL OR unit_content > 0",
            name=op.f("ck_lot_offers_unit_content_positive"),
        ),
        sa.CheckConstraint(
            "(unit_content IS NULL AND content_unit IS NULL) OR "
            "(unit_content IS NOT NULL AND content_unit IS NOT NULL)",
            name=op.f("ck_lot_offers_content_pair"),
        ),
        sa.CheckConstraint("length(currency) = 3", name=op.f("ck_lot_offers_currency_length")),
        sa.ForeignKeyConstraint(
            ["product_id"], ["catalog_products.id"],
            name=op.f("fk_lot_offers_product_id_catalog_products"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lot_offers")),
    )
    op.create_index(op.f("ix_lot_offers_product_id"), "lot_offers", ["product_id"])

    # --- purchase_requests ---------------------------------------------------
    op.create_table(
        "purchase_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("source_order_id", sa.Uuid(), nullable=True),
        sa.Column("delivery_address", sa.String(length=300), nullable=False),
        sa.Column("contact_email", sa.String(length=254), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="DRAFT", nullable=False),
        sa.Column("total_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("total_price >= 0", name=op.f("ck_purchase_requests_total_price_non_negative")),
        sa.CheckConstraint("length(currency) = 3", name=op.f("ck_purchase_requests_currency_length")),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PENDING_SEND', 'SENT', 'CONFIRMED', 'REJECTED', 'CANCELLED', 'FAILED')",
            name=op.f("ck_purchase_requests_purchase_request_status"),
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"], ["suppliers.id"],
            name=op.f("fk_purchase_requests_supplier_id_suppliers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_requests")),
    )
    op.create_index(op.f("ix_purchase_requests_supplier_id"), "purchase_requests", ["supplier_id"])
    op.create_index(op.f("ix_purchase_requests_source_order_id"), "purchase_requests", ["source_order_id"])
    op.create_index(op.f("ix_purchase_requests_status"), "purchase_requests", ["status"])

    # --- purchase_request_items ----------------------------------------------
    op.create_table(
        "purchase_request_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("purchase_request_id", sa.Uuid(), nullable=False),
        sa.Column("lot_offer_id", sa.Uuid(), nullable=False),
        sa.Column("product_name", sa.String(length=150), nullable=False),
        sa.Column("lot_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_of_measure", sa.String(length=50), nullable=False),
        sa.Column("unit_content", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("content_unit", sa.String(length=20), nullable=True),
        sa.Column("number_of_lots", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.CheckConstraint("lot_quantity > 0", name=op.f("ck_purchase_request_items_lot_quantity_positive")),
        sa.CheckConstraint("number_of_lots > 0", name=op.f("ck_purchase_request_items_number_of_lots_positive")),
        sa.CheckConstraint("unit_price >= 0", name=op.f("ck_purchase_request_items_unit_price_non_negative")),
        sa.CheckConstraint("subtotal >= 0", name=op.f("ck_purchase_request_items_subtotal_non_negative")),
        sa.ForeignKeyConstraint(
            ["purchase_request_id"], ["purchase_requests.id"], ondelete="CASCADE",
            name=op.f("fk_purchase_request_items_purchase_request_id_purchase_requests"),
        ),
        sa.ForeignKeyConstraint(
            ["lot_offer_id"], ["lot_offers.id"],
            name=op.f("fk_purchase_request_items_lot_offer_id_lot_offers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_request_items")),
        sa.UniqueConstraint(
            "purchase_request_id", "lot_offer_id",
            name=op.f("uq_purchase_request_items_request_offer"),
        ),
    )
    op.create_index(
        op.f("ix_purchase_request_items_purchase_request_id"),
        "purchase_request_items", ["purchase_request_id"],
    )
    op.create_index(
        op.f("ix_purchase_request_items_lot_offer_id"),
        "purchase_request_items", ["lot_offer_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_purchase_request_items_lot_offer_id"), table_name="purchase_request_items")
    op.drop_index(op.f("ix_purchase_request_items_purchase_request_id"), table_name="purchase_request_items")
    op.drop_table("purchase_request_items")
    op.drop_index(op.f("ix_purchase_requests_status"), table_name="purchase_requests")
    op.drop_index(op.f("ix_purchase_requests_source_order_id"), table_name="purchase_requests")
    op.drop_index(op.f("ix_purchase_requests_supplier_id"), table_name="purchase_requests")
    op.drop_table("purchase_requests")
    op.drop_index(op.f("ix_lot_offers_product_id"), table_name="lot_offers")
    op.drop_table("lot_offers")
    op.drop_index(op.f("ix_catalog_products_category"), table_name="catalog_products")
    op.drop_index(op.f("ix_catalog_products_supplier_id"), table_name="catalog_products")
    op.drop_table("catalog_products")
    op.drop_index(op.f("ix_suppliers_name"), table_name="suppliers")
    op.drop_table("suppliers")
