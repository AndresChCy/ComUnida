"""Immediate payments (Webpay Plus) and units added after paying.

- order_participants.amount_paid: lo que la persona ya pagó, en pesos enteros.
- order_participants.pending_items / pending_amount: unidades extra que quien ya
  pagó quiere llevar. Quedan apartadas (reserved_until) hasta que se apruebe un
  segundo pago solo por la diferencia; recién entonces se suman.
- payments: ahora una participación puede tener varios pagos aprobados (el
  primero y los de unidades extra), pero solo uno en curso (CREATED) a la vez.

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

_LIVE = "status IN ('CREATED', 'AUTHORIZED', 'CAPTURED')"
_OPEN = "status = 'CREATED'"


def upgrade() -> None:
    op.add_column(
        "order_participants",
        sa.Column("amount_paid", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("order_participants", sa.Column("pending_items", sa.JSON(), nullable=True))
    op.add_column("order_participants", sa.Column("pending_amount", sa.Integer(), nullable=True))

    with op.batch_alter_table("order_participants") as batch:
        batch.create_check_constraint(
            op.f("ck_order_participants_amount_paid_not_negative"),
            "amount_paid >= 0",
        )

    op.drop_index("uq_payments_participant_live", table_name="payments")
    op.create_index(
        "uq_payments_participant_open",
        "payments",
        ["participant_id"],
        unique=True,
        postgresql_where=sa.text(_OPEN),
        sqlite_where=sa.text(_OPEN),
    )


def downgrade() -> None:
    op.drop_index("uq_payments_participant_open", table_name="payments")
    op.create_index(
        "uq_payments_participant_live",
        "payments",
        ["participant_id"],
        unique=True,
        postgresql_where=sa.text(_LIVE),
        sqlite_where=sa.text(_LIVE),
    )

    with op.batch_alter_table("order_participants") as batch:
        batch.drop_constraint(
            op.f("ck_order_participants_amount_paid_not_negative"), type_="check"
        )

    op.drop_column("order_participants", "pending_amount")
    op.drop_column("order_participants", "pending_items")
    op.drop_column("order_participants", "amount_paid")
