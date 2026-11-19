import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    JSON,
    Enum,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database import Base


class ParticipantStatus(StrEnum):
    ACTIVE = "ACTIVE"
    WITHDRAWN = "WITHDRAWN"


class OrderParticipant(Base):
    __tablename__ = "order_participants"
    __table_args__ = (
        UniqueConstraint(
            "order_id",
            "user_id",
            name="uq_order_participants_order_user"
        ),
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False
    )

    # Referencia lógica al microservicio Users: UUID sin clave foránea.
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True
    )

    # Detalle por producto (referencias opacas al futuro Catalog).
    item_quantities: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)

    # Cantidad agregada para compatibilidad con pedidos de una sola unidad.
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3),
        nullable=False
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    status: Mapped[ParticipantStatus] = mapped_column(
        Enum(
            ParticipantStatus,
            name="participant_status",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        default=ParticipantStatus.ACTIVE,
        server_default=ParticipantStatus.ACTIVE.value,
        nullable=False
    )
