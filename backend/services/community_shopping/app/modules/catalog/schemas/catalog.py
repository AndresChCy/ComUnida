from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.shared.schemas import ContentOut, PriceOut


class CatalogSupplierResponse(BaseModel):
    id: UUID
    name: str
    model_config = ConfigDict(from_attributes=True)


class CatalogOfferResponse(BaseModel):
    """Un lote: `quantity` unidades de `unit_content` `content_unit` por `total_price`."""

    id: UUID
    quantity: int
    unit_of_measure: str
    unit_content: ContentOut | None
    content_unit: str | None
    total_price: PriceOut
    currency: str
    model_config = ConfigDict(from_attributes=True)


class CatalogProductResponse(BaseModel):
    id: UUID
    supplier: CatalogSupplierResponse
    name: str
    description: str | None
    category: str | None
    brand: str | None
    offers: list[CatalogOfferResponse]
    model_config = ConfigDict(from_attributes=True)
