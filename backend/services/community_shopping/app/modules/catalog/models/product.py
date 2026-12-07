from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.database import Base


class ProductUnit(StrEnum):
    """Unidad en que se cuentan las existencias del producto (como Orders)."""

    UNIT = "UNIT"
    KG = "KG"
    G = "G"
    L = "L"
    ML = "ML"


class ContentUnit(StrEnum):
    """Unidad del contenido de cada unidad: gramos o mililitros.

    Se guarda siempre en la unidad más pequeña y como entero (1 kg = 1000 G,
    5 L = 5000 ML); la pantalla lo muestra en kg o L cuando corresponde.
    """

    G = "G"
    ML = "ML"


class Product(Base):
    """Producto del catálogo.

    Describe lo que interesa a quien compra: marca, presentación, origen,
    contenido de cada unidad (peso o volumen), duración y almacenamiento. El
    precio no está aquí sino en sus lotes (`ProductLot`): un producto se vende
    por lotes de N unidades. Hoy cada producto tiene un solo lote, pero la
    tabla admite varios (por ejemplo de 30 y de 40 unidades).

    El `id` es texto (no UUID) porque los pedidos lo guardan como referencia
    (`product_id`) sin clave foránea y con una copia de los datos de precio.
    """

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(
            "(content_amount IS NULL AND content_unit IS NULL) "
            "OR (content_amount IS NOT NULL AND content_unit IS NOT NULL)",
            name="content_pair",
        ),
        CheckConstraint(
            "content_amount IS NULL OR content_amount > 0",
            name="content_amount_positive",
        ),
        CheckConstraint(
            "shelf_life_days IS NULL OR shelf_life_days > 0",
            name="shelf_life_positive",
        ),
    )

    id: Mapped[str] = mapped_column(String(100), primary_key=True)

    name: Mapped[str] = mapped_column(String(150), nullable=False)

    brand: Mapped[str | None] = mapped_column(String(100), nullable=True)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)

    # Cómo viene cada unidad, por ejemplo "Bolsa de 1 kg".
    presentation: Mapped[str | None] = mapped_column(String(150), nullable=True)

    origin: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Código de barras (EAN/UPC), si se conoce.
    barcode: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)

    # Duración aproximada desde la compra, en días.
    shelf_life_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    storage: Mapped[str | None] = mapped_column(Text, nullable=True)

    unit: Mapped[ProductUnit] = mapped_column(
        Enum(
            ProductUnit,
            name="product_unit",
            native_enum=False,
            length=20,
            create_constraint=True
        ),
        default=ProductUnit.UNIT,
        nullable=False
    )

    # Contenido de CADA unidad (peso o volumen), entero en G o ML.
    content_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)

    content_unit: Mapped[ContentUnit | None] = mapped_column(
        Enum(
            ContentUnit,
            name="content_unit",
            native_enum=False,
            length=10,
            create_constraint=True
        ),
        nullable=True
    )

    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Un producto inactivo no se lista ni se puede pedir, pero los pedidos que
    # ya lo usan conservan su precio.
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

    lots: Mapped[list["ProductLot"]] = relationship(
        back_populates="product",
        order_by="ProductLot.units",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ProductLot(Base):
    """Un lote de un producto: N unidades a un precio en pesos enteros."""

    __tablename__ = "product_lots"
    __table_args__ = (
        UniqueConstraint("product_id", "units", name="uq_product_lots_product_id_units"),
        CheckConstraint("units > 0", name="units_positive"),
        CheckConstraint("price > 0", name="price_positive"),
    )

    id: Mapped[str] = mapped_column(String(120), primary_key=True)

    product_id: Mapped[str] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # Unidades que trae el lote.
    units: Mapped[int] = mapped_column(Integer, nullable=False)

    # Precio del lote completo, en pesos chilenos enteros.
    price: Mapped[int] = mapped_column(Integer, nullable=False)

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False
    )

    product: Mapped[Product] = relationship(back_populates="lots")
