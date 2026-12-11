import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    Index,
    Integer,
    JSON,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database import Base


class PaymentStatus(StrEnum):
    CREATED = "CREATED"          # transacción creada en Transbank, esperando el pago
    AUTHORIZED = "AUTHORIZED"    # retenido, sin cobrar (captura diferida; no se usa hoy)
    CAPTURED = "CAPTURED"        # pago aprobado y cobrado (pago inmediato)
    RELEASED = "RELEASED"        # retención liberada (captura diferida; no se usa hoy)
    FAILED = "FAILED"            # rechazado, cancelado por la persona, vencido o con error


# Estados en los que un pago "sigue vivo" para su participación.
LIVE_STATUSES = (
    PaymentStatus.CREATED,
    PaymentStatus.AUTHORIZED,
    PaymentStatus.CAPTURED,
)


class Payment(Base):
    """Un intento de pago de una participación (Webpay Plus, pago inmediato).

    Una participación puede tener varios pagos aprobados (el primero y los de
    unidades extra), pero solo uno en curso a la vez. Pedido, participación y
    usuario viven en otros microservicios (otras bases de datos): son
    referencias lógicas (UUID) sin clave foránea.
    """

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        # Una participación solo puede tener un pago en curso (CREATED) a la
        # vez; los aprobados y los fallidos quedan como historial.
        Index(
            "uq_payments_participant_open",
            "participant_id",
            unique=True,
            postgresql_where=text("status = 'CREATED'"),
            sqlite_where=text("status = 'CREATED'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    # Referencia lógica a la participación (community_shopping): sin clave foránea.
    participant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True
    )

    # Referencia lógica al pedido (community_shopping): sin clave foránea.
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True
    )

    # Referencia lógica al microservicio Users: UUID sin clave foránea.
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True
    )

    # Identificadores que se envían a Transbank. buy_order admite hasta 26
    # caracteres, por eso no puede ser un UUID.
    buy_order: Mapped[str] = mapped_column(
        String(26),
        nullable=False,
        unique=True
    )

    session_id: Mapped[str] = mapped_column(
        String(61),
        nullable=False
    )

    # Monto en pesos chilenos enteros.
    amount: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[PaymentStatus] = mapped_column(
        Enum(
            PaymentStatus,
            name="payment_status",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        default=PaymentStatus.CREATED,
        server_default=PaymentStatus.CREATED.value,
        nullable=False
    )

    # Token de la transacción: se conoce recién al crearla en Transbank.
    token: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        unique=True
    )

    # La captura debe hacerse con el mismo código de comercio que autorizó.
    commerce_code: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    authorization_code: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    response_code: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    authorized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Límite para capturar; pasado ese momento la retención caduca sola.
    authorization_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    captured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Cuándo se informó el resultado a community_shopping. NULL = pendiente de
    # informar (el pago ya está resuelto aquí, pero la llamada falló); se
    # reintenta cuando la persona vuelve a pasar por /payments/return.
    settled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Última respuesta de Transbank, para auditoría y diagnóstico.
    raw_response: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True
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
