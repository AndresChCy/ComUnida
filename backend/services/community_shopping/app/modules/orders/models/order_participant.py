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
    Integer,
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


class ParticipantPaymentStatus(StrEnum):
    """Estado del pago de una participación (pago con captura diferida).

    PENDING     unidades reservadas, aún sin pago autorizado.
    AUTHORIZED  el monto está retenido en la tarjeta, todavía no cobrado.
    CAPTURED    el pedido se completó y el monto se cobró.
    RELEASED    el pedido se anuló y se liberó la retención.
    EXPIRED     la reserva venció sin pagar.
    FAILED      el pago fue rechazado o falló.
    """

    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    CAPTURED = "CAPTURED"
    RELEASED = "RELEASED"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"


class OrderParticipant(Base):
    __tablename__ = "order_participants"
    __table_args__ = (
        UniqueConstraint(
            "order_id",
            "user_id",
            name="uq_order_participants_order_user"
        ),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("amount_due >= 0", name="amount_due_not_negative"),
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

    payment_status: Mapped[ParticipantPaymentStatus] = mapped_column(
        Enum(
            ParticipantPaymentStatus,
            name="participant_payment_status",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        default=ParticipantPaymentStatus.PENDING,
        server_default=ParticipantPaymentStatus.PENDING.value,
        nullable=False
    )

    # Monto a pagar en pesos chilenos enteros. NULL en pedidos sin precios.
    amount_due: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    # Hasta cuándo se reservan las unidades mientras la persona paga. NULL = sin vencimiento.
    reserved_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )
