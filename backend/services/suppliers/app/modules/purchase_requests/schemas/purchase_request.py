from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

from app.modules.purchase_requests.models.purchase_request import PurchaseRequestStatus

PriceOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.2f}", return_type=str, when_used="json")]
UnitContentOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.3f}", return_type=str, when_used="json")]


class PurchaseItemCreate(BaseModel):
    """Qué oferta y cuántos lotes. NO acepta precio: se lee de la oferta almacenada.

    `extra="forbid"`: si un cliente envía `unit_price` o `subtotal` recibe un 422
    explícito en lugar de que se ignore en silencio.
    """

    model_config = ConfigDict(extra="forbid")

    lot_offer_id: UUID
    number_of_lots: int = Field(gt=0, le=100_000)


class PurchaseRequestCreate(BaseModel):
    """Una solicitud va a UN proveedor. El total lo calcula el backend (no se acepta)."""

    model_config = ConfigDict(extra="forbid")

    supplier_id: UUID
    source_order_id: UUID | None = None
    delivery_address: str = Field(min_length=1, max_length=300)
    contact_email: str = Field(min_length=3, max_length=254)
    items: list[PurchaseItemCreate] = Field(min_length=1, max_length=100)


class PurchaseStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: PurchaseRequestStatus


class PurchaseRequestItemResponse(BaseModel):
    id: UUID
    lot_offer_id: UUID
    product_name: str
    lot_quantity: int
    unit_of_measure: str
    unit_content: UnitContentOut | None
    content_unit: str | None
    number_of_lots: int
    unit_price: PriceOut
    subtotal: PriceOut
    model_config = ConfigDict(from_attributes=True)


class PurchaseRequestResponse(BaseModel):
    id: UUID
    supplier_id: UUID
    source_order_id: UUID | None
    delivery_address: str
    contact_email: str
    status: PurchaseRequestStatus
    total_price: PriceOut
    currency: str
    items: list[PurchaseRequestItemResponse]
    sent_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)
