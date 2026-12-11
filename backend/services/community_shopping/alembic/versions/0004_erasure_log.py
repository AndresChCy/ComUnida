"""Registro de supresiones de datos aplicadas (Ley 21.719).

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "erasure_log",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("memberships_removed", sa.Integer(), nullable=False),
        sa.Column("communities_unlinked", sa.Integer(), nullable=False),
        sa.Column("participations_anonymized", sa.Integer(), nullable=False),
        sa.Column("participations_withdrawn", sa.Integer(), nullable=False),
        sa.Column("orders_unlinked", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("request_id", name=op.f("pk_erasure_log")),
    )
    op.create_index(op.f("ix_erasure_log_completed_at"), "erasure_log", ["completed_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_erasure_log_completed_at"), table_name="erasure_log")
    op.drop_table("erasure_log")
