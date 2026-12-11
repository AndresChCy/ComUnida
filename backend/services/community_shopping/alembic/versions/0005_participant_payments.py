"""Estado de pago, monto y reserva en cada participación.

Los pagos (tabla `payments`) viven en el microservicio de pagos; aquí solo queda lo que
Orders necesita saber de ellos: cuánto debe la persona, cuánto pagó y hasta cuándo se le
reservan las unidades.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_STATUSES = "'PENDING', 'AUTHORIZED', 'CAPTURED', 'RELEASED', 'EXPIRED', 'FAILED'"


def upgrade() -> None:
    op.add_column(
        "order_participants",
        sa.Column("payment_status", sa.String(length=20), server_default="PENDING", nullable=False),
    )
    op.add_column("order_participants", sa.Column("amount_due", sa.Integer(), nullable=True))
    op.add_column(
        "order_participants",
        sa.Column("amount_paid", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "order_participants",
        sa.Column("reserved_until", sa.DateTime(timezone=True), nullable=True),
    )

    with op.batch_alter_table("order_participants") as batch:
        batch.create_check_constraint(
            op.f("ck_order_participants_participant_payment_status"),
            f"payment_status IN ({_STATUSES})",
        )
        batch.create_check_constraint(
            op.f("ck_order_participants_amount_due_not_negative"), "amount_due >= 0"
        )
        batch.create_check_constraint(
            op.f("ck_order_participants_amount_paid_not_negative"), "amount_paid >= 0"
        )


def downgrade() -> None:
    with op.batch_alter_table("order_participants") as batch:
        batch.drop_constraint(
            op.f("ck_order_participants_amount_paid_not_negative"), type_="check"
        )
        batch.drop_constraint(
            op.f("ck_order_participants_amount_due_not_negative"), type_="check"
        )
        batch.drop_constraint(
            op.f("ck_order_participants_participant_payment_status"), type_="check"
        )
        batch.drop_column("reserved_until")
        batch.drop_column("amount_paid")
        batch.drop_column("amount_due")
        batch.drop_column("payment_status")
