"""Add opaque product references and participant quantities per product.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("items", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    op.add_column("order_participants", sa.Column("item_quantities", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))


def downgrade() -> None:
    op.drop_column("order_participants", "item_quantities")
    op.drop_column("orders", "items")
