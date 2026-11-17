from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
)

from app.modules.orders.models.order import OrderStatus, UnitOfMeasure
from app.modules.orders.models.order_participant import ParticipantStatus

Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=150),
]

Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=2000),
]

# Mismo formato que la columna NUMERIC(12, 3).
Amount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)]

# En las respuestas, los decimales salen siempre como texto con 3 decimales
# ("10.000"), para que el formato no dependa del serializador.
AmountOut = Annotated[
    Decimal,
    PlainSerializer(lambda value: f"{value:.3f}", return_type=str, when_used="json"),
]


class OrderCreate(BaseModel):
    community_id: UUID
    created_by: UUID
    title: Title
    description: Description | None = None
    goal_amount: Amount
    unit: UnitOfMeasure
    closing_at: AwareDatetime | None = None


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
    status: OrderStatus
    closing_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ParticipantCreate(BaseModel):
    user_id: UUID
    quantity: Amount


class ParticipantResponse(BaseModel):
    id: UUID
    order_id: UUID
    user_id: UUID
    quantity: AmountOut
    status: ParticipantStatus
    joined_at: datetime

    model_config = ConfigDict(from_attributes=True)
