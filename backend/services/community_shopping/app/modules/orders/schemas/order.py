from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, PlainSerializer,
    StringConstraints, model_validator,
)

from app.modules.orders.models.order import OrderStatus, UnitOfMeasure
from app.modules.orders.models.order_participant import (
    ParticipantPaymentStatus,
    ParticipantStatus,
)

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ProductId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Amount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)]
LotId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Lots = Annotated[int, Field(gt=0, le=10_000)]
AmountOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.3f}", return_type=str, when_used="json")]


class OrderItemCreate(BaseModel):
    """Línea de un pedido.

    **Con catálogo:** `product_id`, `lots` y, si el producto se vende en varios
    lotes, `lot_id`. La unidad, las unidades por lote y el precio los toma el
    servidor del catálogo (el cliente no los envía).
    **Legado (sin precio):** `goal_amount` y `unit`.
    """

    product_id: ProductId
    lots: Lots | None = None
    lot_id: LotId | None = None
    goal_amount: Amount | None = None
    unit: UnitOfMeasure | None = None

    @property
    def is_priced(self) -> bool:
        return self.lots is not None

    @model_validator(mode="after")
    def validate_line(self):
        if self.lots is not None:
            if self.goal_amount is not None or self.unit is not None:
                raise ValueError("Do not send goal_amount or unit together with lots: they come from the catalog")
        elif self.goal_amount is None or self.unit is None:
            raise ValueError("Provide lots, or goal_amount and unit")

        if self.lot_id is not None and self.lots is None:
            raise ValueError("lot_id can only be sent together with lots")

        return self


class OrderItemResponse(BaseModel):
    product_id: str
    product_name: str | None = None
    goal_amount: AmountOut
    unit: UnitOfMeasure
    lot_id: str | None = None
    content_amount: int | None = None
    content_unit: str | None = None
    image_url: str | None = None
    lots: int | None = None
    lot_units: int | None = None
    lot_price: int | None = None
    subtotal: int | None = None
    shipping_amount: int | None = None
    unit_price: int | None = None


class OrderCreate(BaseModel):
    community_id: UUID
    created_by: UUID
    title: Title
    description: Description | None = None
    goal_amount: Amount | None = None
    unit: UnitOfMeasure | None = None
    items: list[OrderItemCreate] = Field(default_factory=list, max_length=50)
    closing_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_order_items(self):
        if not self.items and (self.goal_amount is None or self.unit is None):
            raise ValueError("Provide items or the legacy goal_amount and unit fields")
        if self.items:
            ids = [item.product_id for item in self.items]
            if len(ids) != len(set(ids)):
                raise ValueError("A product can only appear once in an order")
            if len({item.is_priced for item in self.items}) > 1:
                raise ValueError("Either all products of an order have a price or none do")
        return self


class OrderStatusUpdate(BaseModel):
    user_id: UUID
    status: OrderStatus


class OrderResponse(BaseModel):
    id: UUID
    community_id: UUID
    created_by: UUID
    title: str
    description: str | None
    goal_amount: AmountOut
    unit: UnitOfMeasure
    items: list[OrderItemResponse] = Field(default_factory=list)
    shipping_rate_bps: int | None = None
    status: OrderStatus
    closing_at: datetime | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ParticipantItemCreate(BaseModel):
    product_id: ProductId
    quantity: Amount


class ParticipantCreate(BaseModel):
    user_id: UUID
    quantity: Amount | None = None
    items: list[ParticipantItemCreate] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_participation(self):
        if not self.items and self.quantity is None:
            raise ValueError("Provide a quantity or item quantities")
        ids = [item.product_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("A product can only appear once in a participation")
        return self


class ParticipantAdd(BaseModel):
    """Unidades que una persona suma a su participación ya activa."""

    quantity: Amount | None = None
    items: list[ParticipantItemCreate] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_addition(self):
        if not self.items and self.quantity is None:
            raise ValueError("Provide a quantity or item quantities")
        ids = [item.product_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("A product can only appear once in an addition")
        return self


class ParticipantItemResponse(BaseModel):
    product_id: str
    quantity: AmountOut


class ParticipantResponse(BaseModel):
    id: UUID
    order_id: UUID
    user_id: UUID
    quantity: AmountOut
    item_quantities: list[ParticipantItemResponse] = Field(default_factory=list)
    status: ParticipantStatus
    payment_status: ParticipantPaymentStatus
    amount_due: int | None = None
    amount_paid: int = 0
    pending_items: list[ParticipantItemResponse] | None = None
    pending_amount: int | None = None
    reserved_until: datetime | None = None
    joined_at: datetime
    model_config = ConfigDict(from_attributes=True)


class QuoteItemRequest(BaseModel):
    product_id: ProductId
    lot_id: LotId | None = None
    lots: Lots


class QuoteRequest(BaseModel):
    items: list[QuoteItemRequest] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def validate_unique_products(self):
        ids = [item.product_id for item in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("A product can only appear once in a quote")
        return self


class QuoteItemResponse(BaseModel):
    product_id: str
    product_name: str
    lot_id: str
    content_amount: int | None = None
    content_unit: str | None = None
    unit: UnitOfMeasure
    lots: int
    lot_units: int
    lot_price: int
    total_units: int
    subtotal: int
    shipping_amount: int
    total: int
    unit_price: int


class QuoteResponse(BaseModel):
    shipping_rate_bps: int
    items: list[QuoteItemResponse]
    subtotal: int
    shipping_amount: int
    total: int
