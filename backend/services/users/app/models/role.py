from __future__ import annotations

import uuid

from fastapi_users_db_sqlalchemy.generics import GUID
from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Table, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

# Tabla intermedia usuarios <-> roles globales.
user_roles = Table(
    "user_roles",
    Base.metadata,
    Column(
        "user_id", GUID, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    ),
    Column(
        "role_id", GUID, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    ),
    Column(
        "assigned_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    # La PK compuesta cubre búsquedas por user_id; este índice cubre "usuarios de un rol".
    Index("ix_user_roles_role_id", "role_id"),
)


class Role(TimestampMixin, Base):
    """Rol GLOBAL (de plataforma). Los roles de dominio (comunidad, pedidos...)
    pertenecen a sus propios microservicios."""

    __tablename__ = "roles"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
