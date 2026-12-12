from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, PlainSerializer,
    StringConstraints, model_validator,
)

from app.modules.orders.models.order import OrderStatus, UnitOfMeasure
from app.modules.orders.models.order_participant import ParticipantPaymentStatus, ParticipantStatus

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ProductId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Amount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)]
AmountOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.3f}", return_type=str, when_used="json")]


class OrderItemCreate(BaseModel):
    product_id: ProductId
    goal_amount: Amount
    unit: UnitOfMeasure
    # Lote (oferta) de Suppliers que fija la meta: la meta es exactamente el contenido de ese lote.
    # Opcional por compatibilidad: sin él, se usa la oferta de menor precio por unidad y la meta es libre.
    lot_offer_id: UUID | None = None


class OrderItemResponse(BaseModel):
    product_id: str
    goal_amount: AmountOut
    unit: UnitOfMeasure
    # Snapshot tomado del catálogo de Suppliers al crear el pedido. Nulos en los
    # pedidos anteriores a la integración o con SUPPLIERS_VALIDATE_PRODUCTS=false.
    supplier_id: UUID | None = None
    product_name: str | None = None
    # Oferta (lote) de Suppliers elegida y precio por unidad en pesos enteros, con envío
    # estimado incluido. Nulos si el producto no tiene una oferta cobrable en CLP.
    lot_offer_id: UUID | None = None
    unit_price: int | None = None


class OrderCreate(BaseModel):
    community_id: UUID
    # Deprecado: la identidad sale del token. Si se envía, debe coincidir con él.
    created_by: UUID | None = Field(default=None, json_schema_extra={"deprecated": True})
    title: Title
    description: Description | None = None
    goal_amount: Amount | None = None
    unit: UnitOfMeasure | None = None
    items: list[OrderItemCreate] = Field(default_factory=list, max_length=50)
    # Obligatoria: fecha límite para sumarse y pagar (futura y a lo más 7 días adelante; lo valida el servicio).
    closing_at: AwareDatetime

    @model_validator(mode="after")
    def validate_order_items(self):
        if not self.items and (self.goal_amount is None or self.unit is None):
            raise ValueError("Provide items or the legacy goal_amount and unit fields")
        if self.items:
            ids = [item.product_id for item in self.items]
            if len(ids) != len(set(ids)):
                raise ValueError("A product can only appear once in an order")
        return self


class OrderStatusUpdate(BaseModel):
    # Deprecado: quien cambia el estado sale del token.
    user_id: UUID | None = Field(default=None, json_schema_extra={"deprecated": True})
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
    status: OrderStatus
    closing_at: datetime | None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ParticipantItemCreate(BaseModel):
    product_id: ProductId
    quantity: Amount


class ParticipantCreate(BaseModel):
    # Deprecado: participa el usuario del token.
    user_id: UUID | None = Field(default=None, json_schema_extra={"deprecated": True})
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
    joined_at: datetime
    payment_status: ParticipantPaymentStatus
    # Pesos enteros; amount_due es nulo si el pedido no tiene precio.
    amount_due: int | None = None
    amount_paid: int = 0
    reserved_until: datetime | None = None
    model_config = ConfigDict(from_attributes=True)
