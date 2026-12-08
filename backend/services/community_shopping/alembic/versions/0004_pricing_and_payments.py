"""Pricing, payment state on participants and payments table.

- orders.shipping_rate_bps: tasa de envío estimada usada para calcular precios.
- order_participants: payment_status, amount_due, reserved_until.
- payments: registro de intentos de pago (Webpay Plus, captura diferida).

Los precios de cada línea viven dentro de orders.items (JSON): no necesitan
columnas nuevas.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_LIVE = "status IN ('CREATED', 'AUTHORIZED', 'CAPTURED')"


def upgrade() -> None:
    op.add_column("orders", sa.Column("shipping_rate_bps", sa.Integer(), nullable=True))

    op.add_column(
        "order_participants",
        sa.Column(
            "payment_status",
            sa.String(length=20),
            server_default="PENDING",
            nullable=False,
        ),
    )
    op.add_column("order_participants", sa.Column("amount_due", sa.Integer(), nullable=True))
    op.add_column(
        "order_participants",
        sa.Column("reserved_until", sa.DateTime(timezone=True), nullable=True),
    )
    with op.batch_alter_table("order_participants") as batch:
        batch.create_check_constraint(
            op.f("ck_order_participants_participant_payment_status"),
            "payment_status IN ('PENDING', 'AUTHORIZED', 'CAPTURED', 'RELEASED', 'EXPIRED', 'FAILED')",
        )
        batch.create_check_constraint(
            op.f("ck_order_participants_amount_due_not_negative"),
            "amount_due >= 0",
        )

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("buy_order", sa.String(length=26), nullable=False),
        sa.Column("session_id", sa.String(length=61), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="CREATED", nullable=False),
        sa.Column("token", sa.String(length=64), nullable=True),
        sa.Column("commerce_code", sa.String(length=20), nullable=True),
        sa.Column("authorization_code", sa.String(length=20), nullable=True),
        sa.Column("response_code", sa.Integer(), nullable=True),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("authorization_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("raw_response", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name=op.f("ck_payments_amount_positive")),
        sa.CheckConstraint(
            "status IN ('CREATED', 'AUTHORIZED', 'CAPTURED', 'RELEASED', 'FAILED')",
            name=op.f("ck_payments_payment_status"),
        ),
        sa.ForeignKeyConstraint(
            ["participant_id"], ["order_participants.id"],
            name=op.f("fk_payments_participant_id_order_participants"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"],
            name=op.f("fk_payments_order_id_orders"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint("buy_order", name=op.f("uq_payments_buy_order")),
        sa.UniqueConstraint("token", name=op.f("uq_payments_token")),
    )
    op.create_index(op.f("ix_payments_participant_id"), "payments", ["participant_id"])
    op.create_index(op.f("ix_payments_order_id"), "payments", ["order_id"])
    op.create_index(op.f("ix_payments_user_id"), "payments", ["user_id"])
    op.create_index(
        "uq_payments_participant_live",
        "payments",
        ["participant_id"],
        unique=True,
        postgresql_where=sa.text(_LIVE),
        sqlite_where=sa.text(_LIVE),
    )


def downgrade() -> None:
    op.drop_index("uq_payments_participant_live", table_name="payments")
    op.drop_index(op.f("ix_payments_user_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_order_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_participant_id"), table_name="payments")
    op.drop_table("payments")

    with op.batch_alter_table("order_participants") as batch:
        batch.drop_constraint(
            op.f("ck_order_participants_amount_due_not_negative"), type_="check"
        )
        batch.drop_constraint(
            op.f("ck_order_participants_participant_payment_status"), type_="check"
        )
    op.drop_column("order_participants", "reserved_until")
    op.drop_column("order_participants", "amount_due")
    op.drop_column("order_participants", "payment_status")

    op.drop_column("orders", "shipping_rate_bps")
