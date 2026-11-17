"""initial schema: communities, orders, order_participants

Users vive en otro microservicio: aquí no hay tabla `users` y las columnas
`created_by` / `user_id` son UUID sin clave foránea.

Revision ID: 0001
Revises:
Create Date: 2026-11-15
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- communities (esquema original del módulo, sin cambios) --------------
    op.create_table(
        "communities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("location", sa.String(length=150), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_communities")),
    )

    # --- orders --------------------------------------------------------------
    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("goal_amount", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="OPEN", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("closing_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "goal_amount > 0",
            name=op.f("ck_orders_goal_amount_positive"),
        ),
        sa.CheckConstraint(
            "unit IN ('UNIT', 'KG', 'G', 'L', 'ML')",
            name=op.f("ck_orders_unit_of_measure"),
        ),
        sa.CheckConstraint(
            "status IN ('OPEN', 'CLOSED', 'COMPLETED', 'CANCELLED')",
            name=op.f("ck_orders_order_status"),
        ),
        sa.ForeignKeyConstraint(
            ["community_id"], ["communities.id"],
            name=op.f("fk_orders_community_id_communities"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
    )
    op.create_index(op.f("ix_orders_community_id"), "orders", ["community_id"])
    op.create_index(op.f("ix_orders_created_by"), "orders", ["created_by"])

    # --- order_participants --------------------------------------------------
    op.create_table(
        "order_participants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="ACTIVE", nullable=False),
        sa.CheckConstraint(
            "quantity > 0",
            name=op.f("ck_order_participants_quantity_positive"),
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'WITHDRAWN')",
            name=op.f("ck_order_participants_participant_status"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], ondelete="CASCADE",
            name=op.f("fk_order_participants_order_id_orders"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_participants")),
        sa.UniqueConstraint(
            "order_id", "user_id",
            name=op.f("uq_order_participants_order_user"),
        ),
    )
    op.create_index(
        op.f("ix_order_participants_user_id"), "order_participants", ["user_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_order_participants_user_id"), table_name="order_participants")
    op.drop_table("order_participants")
    op.drop_index(op.f("ix_orders_created_by"), table_name="orders")
    op.drop_index(op.f("ix_orders_community_id"), table_name="orders")
    op.drop_table("orders")
    op.drop_table("communities")
