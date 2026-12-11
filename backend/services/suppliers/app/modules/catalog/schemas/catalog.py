from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

# Entrada: número o texto decimal, sin float implícito en los cálculos.
Price = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
UnitContent = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)]

# Salida: SIEMPRE texto con decimales fijos ("8000.00"), nunca un número JSON.
# Es exactamente el mismo formato que devuelve gRPC.
PriceOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.2f}", return_type=str, when_used="json")]
UnitContentOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.3f}", return_type=str, when_used="json")]


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, max_length=100)
    brand: str | None = Field(default=None, max_length=100)


class ProductUpdate(BaseModel):
    """Actualización parcial. El proveedor de un producto no se puede cambiar."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, max_length=100)
    brand: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class OfferCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(gt=0, le=1_000_000, description="Unidades que contiene el lote")
    unit_of_measure: str = Field(min_length=1, max_length=50, description="bolsa, botella, caja...")
    unit_content: UnitContent | None = Field(default=None, description="Contenido de cada unidad")
    content_unit: str | None = Field(default=None, max_length=20, description="kg, g, L, ml...")
    total_price: Price = Field(description="Precio de TODO el lote")
    currency: str = Field(default="CLP", min_length=3, max_length=3)


class OfferUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int | None = Field(default=None, gt=0, le=1_000_000)
    unit_of_measure: str | None = Field(default=None, max_length=50)
    unit_content: UnitContent | None = None
    content_unit: str | None = Field(default=None, max_length=20)
    total_price: Price | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    is_active: bool | None = None


class LotOfferResponse(BaseModel):
    id: UUID
    product_id: UUID
    quantity: int
    unit_of_measure: str
    unit_content: UnitContentOut | None
    content_unit: str | None
    total_price: PriceOut
    currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class SupplierRef(BaseModel):
    """Identifica al proveedor de cada producto del catálogo unificado."""

    id: UUID
    name: str
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class ProductResponse(BaseModel):
    id: UUID
    supplier: SupplierRef
    name: str
    description: str | None
    category: str | None
    brand: str | None
    is_active: bool
    offers: list[LotOfferResponse]
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
