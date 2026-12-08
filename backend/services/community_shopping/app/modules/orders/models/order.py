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
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database import Base


class OrderStatus(StrEnum):
    OPEN = "OPEN"              # acepta participantes
    CLOSED = "CLOSED"          # ya no acepta participantes
    COMPLETED = "COMPLETED"    # el pedido se dio por finalizado
    CANCELLED = "CANCELLED"


class UnitOfMeasure(StrEnum):
    UNIT = "UNIT"
    KG = "KG"
    G = "G"
    L = "L"
    ML = "ML"


# Transiciones válidas. Los estados finales no tienen salida.
ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.OPEN: frozenset({OrderStatus.CLOSED, OrderStatus.CANCELLED}),
    OrderStatus.CLOSED: frozenset({OrderStatus.COMPLETED, OrderStatus.CANCELLED}),
    OrderStatus.COMPLETED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("goal_amount > 0", name="goal_amount_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    community_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("communities.id"),
        nullable=False,
        index=True
    )

    # Referencia lógica al microservicio Users: UUID sin clave foránea.
    created_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True
    )

    title: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    # Referencias opacas al futuro microservicio Catalog. No hay FK ni validación externa.
    items: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    # Meta del pedido: cantidad total a reunir, expresada en `unit`.
    goal_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 3),
        nullable=False
    )

    unit: Mapped[UnitOfMeasure] = mapped_column(
        Enum(
            UnitOfMeasure,
            name="unit_of_measure",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        nullable=False
    )

    status: Mapped[OrderStatus] = mapped_column(
        Enum(
            OrderStatus,
            name="order_status",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        default=OrderStatus.OPEN,
        server_default=OrderStatus.OPEN.value,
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

    closing_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Tasa de envío estimada (puntos base) con la que se calcularon los precios
    # de las líneas. NULL en pedidos sin precios (legados).
    shipping_rate_bps: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )
