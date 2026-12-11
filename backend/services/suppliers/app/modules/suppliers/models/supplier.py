import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, Uuid, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database import Base


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    # Nombre comercial.
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)

    # Identificador tributario (RUT u otro). Opcional; no se asume formato chileno.
    rut: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Destino de las solicitudes de compra.
    email: Mapped[str] = mapped_column(String(254), nullable=False)

    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)

    address: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # Desactivar no borra: el historial de solicitudes sigue apuntando al proveedor.
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
