from __future__ import annotations

from fastapi_users_db_sqlalchemy import SQLAlchemyBaseUserTableUUID
from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.role import Role, user_roles


class User(SQLAlchemyBaseUserTableUUID, TimestampMixin, Base):
    __tablename__ = "users"
    # Listados paginados ordenados por antigüedad.
    __table_args__ = (Index("ix_users_created_at", "created_at"),)

    # Hereda de FastAPI Users: id (UUID), hashed_password, is_active, is_superuser,
    # is_verified. Se redefine `email` para respetar VARCHAR(255) del diseño.
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    rut: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)

    roles: Mapped[list[Role]] = relationship(
        secondary=user_roles, lazy="selectin", order_by=Role.name
    )
