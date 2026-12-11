import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, Uuid, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.database import Base

if TYPE_CHECKING:
    from app.modules.catalog.models.lot_offer import LotOffer


class CatalogProduct(Base):
    """Producto de UN proveedor.

    Productos de distintos proveedores nunca se agrupan, aunque coincidan el
    nombre o la marca: cada proveedor tiene su propio registro.
    """

    __tablename__ = "catalog_products"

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

    name: Mapped[str] = mapped_column(String(150), nullable=False)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    category: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    brand: Mapped[str | None] = mapped_column(String(100), nullable=True)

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

    # selectin: se cargan con una consulta adicional (sin JOIN), por eso
    # funcionan junto a SELECT ... FOR UPDATE y no hay cargas perezosas al
    # serializar la respuesta.
    offers: Mapped[list["LotOffer"]] = relationship(
        back_populates="product",
        lazy="selectin",
        order_by="LotOffer.quantity, LotOffer.id",
    )
