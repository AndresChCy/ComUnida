from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, PlainSerializer,
    StringConstraints, model_validator,
)

from app.modules.orders.models.order import OrderStatus, UnitOfMeasure
from app.modules.orders.models.order_participant import ParticipantStatus

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ProductId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Amount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)]
AmountOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.3f}", return_type=str, when_used="json")]


class OrderItemCreate(BaseModel):
    product_id: ProductId
    goal_amount: Amount
    unit: UnitOfMeasure


class OrderItemResponse(BaseModel):
    product_id: str
    goal_amount: AmountOut
    unit: UnitOfMeasure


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
    model_config = ConfigDict(from_attributes=True)
