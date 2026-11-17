"""communities: created_by, updated_at y tabla community_members

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-17
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- communities: campos nuevos ------------------------------------------
    # created_by es una referencia lógica a Users (sin FK) y admite NULL porque
    # las comunidades sembradas no tienen creador.
    op.add_column("communities", sa.Column("created_by", sa.Uuid(), nullable=True))
    op.add_column(
        "communities",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(op.f("ix_communities_created_by"), "communities", ["created_by"])

    # --- community_members -----------------------------------------------------
    op.create_table(
        "community_members",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.CheckConstraint(
            "role IN ('ADMIN', 'MEMBER')",
            name=op.f("ck_community_members_community_role"),
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'PENDING', 'REMOVED')",
            name=op.f("ck_community_members_membership_status"),
        ),
        sa.ForeignKeyConstraint(
            ["community_id"], ["communities.id"],
            name=op.f("fk_community_members_community_id_communities"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_members")),
        sa.UniqueConstraint(
            "user_id", "community_id",
            name=op.f("uq_community_members_user_community"),
        ),
    )
    op.create_index(op.f("ix_community_members_user_id"), "community_members", ["user_id"])
    op.create_index(op.f("ix_community_members_community_id"), "community_members", ["community_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_community_members_community_id"), table_name="community_members")
    op.drop_index(op.f("ix_community_members_user_id"), table_name="community_members")
    op.drop_table("community_members")

    op.drop_index(op.f("ix_communities_created_by"), table_name="communities")
    op.drop_column("communities", "updated_at")
    op.drop_column("communities", "created_by")
