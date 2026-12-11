import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.database import Base

if TYPE_CHECKING:
    from app.modules.purchase_requests.models.purchase_request_item import (
        PurchaseRequestItem,
    )


class PurchaseRequestStatus(StrEnum):
    DRAFT = "DRAFT"                  # solicitud creada
    PENDING_SEND = "PENDING_SEND"    # lista para enviarse
    SENT = "SENT"                    # el correo salió; NO implica que el proveedor acepte
    CONFIRMED = "CONFIRMED"          # el proveedor confirmó la compra
    REJECTED = "REJECTED"            # el proveedor la rechazó
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"                # falló el envío; puede reintentarse


S = PurchaseRequestStatus

# Transiciones válidas. CONFIRMED, REJECTED y CANCELLED son finales.
ALLOWED_TRANSITIONS: dict[PurchaseRequestStatus, frozenset[PurchaseRequestStatus]] = {
    S.DRAFT: frozenset({S.PENDING_SEND, S.CANCELLED}),
    S.PENDING_SEND: frozenset({S.SENT, S.FAILED, S.CANCELLED}),
    # Cancelar tras el envío solo deja constancia local: no avisa al proveedor.
    S.SENT: frozenset({S.CONFIRMED, S.REJECTED, S.CANCELLED}),
    S.FAILED: frozenset({S.PENDING_SEND, S.CANCELLED}),
    S.CONFIRMED: frozenset(),
    S.REJECTED: frozenset(),
    S.CANCELLED: frozenset(),
}

# Reflejan el resultado real de un envío: solo los fija la operación "enviar",
# nunca una actualización manual de estado (que permitiría fingir un envío).
SYSTEM_MANAGED_STATUSES = frozenset({S.SENT, S.FAILED})

# Estados desde los que se puede (re)intentar el envío.
SENDABLE_STATUSES = frozenset({S.DRAFT, S.PENDING_SEND, S.FAILED})


class PurchaseRequest(Base):
    """Solicitud de compra dirigida a UN proveedor."""

    __tablename__ = "purchase_requests"
    __table_args__ = (
        CheckConstraint("total_price >= 0", name="total_price_non_negative"),
        CheckConstraint("length(currency) = 3", name="currency_length"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    supplier_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("suppliers.id"),
        nullable=False,
        index=True
    )

    # Referencia lógica al pedido de otro microservicio (CommunityShopping):
    # UUID sin clave foránea; este servicio no conoce sus tablas.
    source_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True
    )

    delivery_address: Mapped[str] = mapped_column(String(300), nullable=False)

    contact_email: Mapped[str] = mapped_column(String(254), nullable=False)

    status: Mapped[PurchaseRequestStatus] = mapped_column(
        Enum(
            PurchaseRequestStatus,
            name="purchase_request_status",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        default=PurchaseRequestStatus.DRAFT,
        server_default=PurchaseRequestStatus.DRAFT.value,
        nullable=False,
        index=True
    )

    # Calculado en el backend: SUM(number_of_lots * unit_price).
    total_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    # Moneda común a todas las líneas (se exige que coincidan).
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # Cuándo salió el correo y, si el último intento falló, por qué.
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)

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

    items: Mapped[list["PurchaseRequestItem"]] = relationship(
        back_populates="purchase_request",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="PurchaseRequestItem.product_name, PurchaseRequestItem.id",
    )
