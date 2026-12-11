from __future__ import annotations

import uuid
from datetime import datetime

from fastapi_users_db_sqlalchemy.generics import GUID
from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

_PENDING = text("status = 'pending'")


class DataErasureRequest(TimestampMixin, Base):
    """Libro de solicitudes de supresión (accountability).

    NO contiene datos personales: solo UUID opacos, estados y fechas. Por eso NO tiene
    clave foránea a ``users`` (la fila de usuario se elimina; este registro permanece para
    poder demostrar el cumplimiento de plazos y decisiones). ``created_at`` = fecha de ingreso.
    """

    __tablename__ = "data_erasure_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','completed','rejected')", name="status_valid"
        ),
        CheckConstraint("channel IN ('self_service','officer')", name="channel_valid"),
        Index("ix_data_erasure_requests_subject_user_id", "subject_user_id"),
        Index("ix_data_erasure_requests_status_due_at", "status", "due_at"),
        # A lo sumo UNA solicitud abierta por titular (índice único parcial).
        Index(
            "uq_data_erasure_requests_open_subject",
            "subject_user_id",
            unique=True,
            postgresql_where=_PENDING,
            sqlite_where=_PENDING,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    subject_user_id: Mapped[uuid.UUID] = mapped_column(GUID, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, nullable=True)
    identity_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    # Texto libre del solicitante/oficial. Se BORRA al completar (podría contener datos personales).
    request_note: Mapped[str | None] = mapped_column(String(500), nullable=True)

    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    extended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    extension_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID, nullable=True)
    rejection_ground: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Rechazo: fundamento comunicado al titular. Completada: revisión de excepciones del oficial.
    resolution_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
