from __future__ import annotations

import uuid

from fastapi_users_db_sqlalchemy.generics import GUID
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class ServiceClient(TimestampMixin, Base):
    """Credencial de máquina de otro microservicio. NO es un usuario (sin RUT ni datos personales)."""

    __tablename__ = "service_clients"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(1024), nullable=False)
    scopes: Mapped[str] = mapped_column(
        String(500), nullable=False
    )  # separados por espacio
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    @property
    def scope_set(self) -> frozenset[str]:
        return frozenset(self.scopes.split())
