import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.database import Base

if TYPE_CHECKING:
    from app.modules.purchase_requests.models.purchase_request import PurchaseRequest


class PurchaseRequestItem(Base):
    """Línea de una solicitud, con los datos comerciales *congelados* (snapshot).

    Nada aquí se recalcula desde el catálogo: si luego cambia el precio o la
    presentación de la oferta, la solicitud conserva lo que se pidió.
    """

    __tablename__ = "purchase_request_items"
    __table_args__ = (
        UniqueConstraint(
            "purchase_request_id",
            "lot_offer_id",
            name="uq_purchase_request_items_request_offer"
        ),
        CheckConstraint("lot_quantity > 0", name="lot_quantity_positive"),
        CheckConstraint("number_of_lots > 0", name="number_of_lots_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
        CheckConstraint("subtotal >= 0", name="subtotal_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    purchase_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("purchase_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # Oferta original. Las ofertas nunca se borran (solo se desactivan), así que
    # la clave foránea es segura y conserva la trazabilidad.
    lot_offer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lot_offers.id"),
        nullable=False,
        index=True
    )

    # --- snapshot de la presentación ---
    product_name: Mapped[str] = mapped_column(String(150), nullable=False)

    lot_quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    unit_of_measure: Mapped[str] = mapped_column(String(50), nullable=False)

    unit_content: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)

    content_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # --- lo solicitado y su precio al momento de crear la solicitud ---
    number_of_lots: Mapped[int] = mapped_column(Integer, nullable=False)

    # Precio de UN lote (el `total_price` de la oferta en ese instante).
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    purchase_request: Mapped["PurchaseRequest"] = relationship(back_populates="items")
