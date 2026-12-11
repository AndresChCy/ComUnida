"""Ley 21.719: libro de solicitudes de supresión y roles de protección de datos

Revision ID: 0002
Revises: 0001
Create Date: 2026-02-01 00:00:00
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from fastapi_users_db_sqlalchemy.generics import GUID

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = {
    "data-protection-officer": "Gestiona y ejecuta solicitudes de supresión de datos (Ley 21.719)",
    "erasure-feed-reader": "Solo lectura del feed de supresiones (cuentas de servicio)",
}


def upgrade() -> None:
    op.create_table(
        "data_erasure_requests",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("subject_user_id", GUID(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("requested_by_user_id", GUID(), nullable=True),
        sa.Column("identity_verified", sa.Boolean(), nullable=False),
        sa.Column("request_note", sa.String(length=500), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("extended", sa.Boolean(), nullable=False),
        sa.Column("extension_reason", sa.String(length=500), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_user_id", GUID(), nullable=True),
        sa.Column("rejection_ground", sa.String(length=50), nullable=True),
        sa.Column("resolution_note", sa.String(length=1000), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending','completed','rejected')",
            name=op.f("ck_data_erasure_requests_status_valid"),
        ),
        sa.CheckConstraint(
            "channel IN ('self_service','officer')",
            name=op.f("ck_data_erasure_requests_channel_valid"),
        ),
        # Sin FK a users a propósito: el registro debe sobrevivir a la eliminación del usuario.
        sa.PrimaryKeyConstraint("id", name=op.f("pk_data_erasure_requests")),
    )
    op.create_index(
        "ix_data_erasure_requests_subject_user_id",
        "data_erasure_requests",
        ["subject_user_id"],
    )
    op.create_index(
        "ix_data_erasure_requests_status_due_at",
        "data_erasure_requests",
        ["status", "due_at"],
    )
    op.create_index(
        "uq_data_erasure_requests_open_subject",
        "data_erasure_requests",
        ["subject_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
        sqlite_where=sa.text("status = 'pending'"),
    )

    roles = sa.table(
        "roles",
        sa.column("id", GUID()),
        sa.column("name", sa.String()),
        sa.column("description", sa.String()),
    )
    op.bulk_insert(
        roles,
        [
            {"id": uuid.uuid4(), "name": name, "description": desc}
            for name, desc in ROLES.items()
        ],
    )


def downgrade() -> None:
    roles = sa.table("roles", sa.column("name", sa.String()))
    op.execute(roles.delete().where(roles.c.name.in_(list(ROLES))))
    op.drop_index(
        "uq_data_erasure_requests_open_subject", table_name="data_erasure_requests"
    )
    op.drop_index(
        "ix_data_erasure_requests_status_due_at", table_name="data_erasure_requests"
    )
    op.drop_index(
        "ix_data_erasure_requests_subject_user_id", table_name="data_erasure_requests"
    )
    op.drop_table("data_erasure_requests")
