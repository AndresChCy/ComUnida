from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.orders.schemas.order import ProductId
from app.shared.schemas import ContentOut, PriceOut

Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]


class PurchaseLineCreate(BaseModel):
    """Una línea de la compra: producto del pedido, lote elegido y cuántos lotes.

    No lleva precio: Suppliers lo calcula con el precio vigente de la oferta.
    """

    model_config = ConfigDict(extra="forbid")

    product_id: ProductId
    lot_offer_id: UUID
    number_of_lots: int = Field(gt=0, le=100_000)


class PurchaseRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Deprecado: la identidad sale del token. Si se envía, debe coincidir con él.
    user_id: UUID | None = Field(default=None, json_schema_extra={"deprecated": True})
    delivery_address: Address
    contact_email: Email
    items: list[PurchaseLineCreate] = Field(min_length=1, max_length=50)


class PurchaseRequestSend(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Deprecado: la identidad sale del token. Si se envía, debe coincidir con él.
    user_id: UUID | None = Field(default=None, json_schema_extra={"deprecated": True})


class PurchaseRequestItemResponse(BaseModel):
    lot_offer_id: UUID
    product_name: str
    lot_quantity: int
    unit_of_measure: str
    unit_content: ContentOut | None
    content_unit: str | None
    number_of_lots: int
    unit_price: PriceOut
    subtotal: PriceOut
    model_config = ConfigDict(from_attributes=True)


class PurchaseRequestResponse(BaseModel):
    """Solicitud de compra tal como la gestiona Suppliers (fuente de verdad)."""

    id: UUID
    supplier_id: UUID
    source_order_id: UUID | None
    delivery_address: str
    contact_email: str
    status: str
    total_price: PriceOut
    currency: str
    items: list[PurchaseRequestItemResponse]
    sent_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
