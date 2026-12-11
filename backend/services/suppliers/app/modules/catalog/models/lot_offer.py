import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Uuid,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.database import Base

if TYPE_CHECKING:
    from app.modules.catalog.models.catalog_product import CatalogProduct


class LotOffer(Base):
    """Presentación comercial (lote) de un producto, con su propio precio.

    Se distinguen tres datos que no deben confundirse:

    * `quantity`       -> cuántas unidades trae el lote        (p. ej. 10 bolsas)
    * `unit_content`   -> cuánto contiene cada unidad          (p. ej. 1 kg)
    * `total_price`    -> precio de TODO el lote               (p. ej. $8.000)

    Un mismo producto puede tener varias ofertas (10 bolsas, 100 bolsas...),
    cada una con precio independiente.
    """

    __tablename__ = "lot_offers"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("total_price >= 0", name="total_price_non_negative"),
        CheckConstraint(
            "unit_content IS NULL OR unit_content > 0",
            name="unit_content_positive"
        ),
        # El contenido y su unidad van juntos o ninguno.
        CheckConstraint(
            "(unit_content IS NULL AND content_unit IS NULL) OR "
            "(unit_content IS NOT NULL AND content_unit IS NOT NULL)",
            name="content_pair"
        ),
        CheckConstraint("length(currency) = 3", name="currency_length"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("catalog_products.id"),
        nullable=False,
        index=True
    )

    # Unidades que contiene el lote.
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    # Unidad comercial: bolsa, botella, caja...
    unit_of_measure: Mapped[str] = mapped_column(String(50), nullable=False)

    # Contenido de cada unidad (opcional): 1 kg, 0.5 L...
    unit_content: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)

    content_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Dinero: siempre Numeric/Decimal, nunca float.
    total_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    currency: Mapped[str] = mapped_column(
        String(3),
        default="CLP",
        server_default="CLP",
        nullable=False
    )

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

    product: Mapped["CatalogProduct"] = relationship(back_populates="offers")
