from uuid import UUID

from pydantic import BaseModel, Field

from app.models.payment import PaymentStatus


class PaymentCreate(BaseModel):
    order_id: UUID
    # Deprecado: paga el usuario del token. Si se envía, debe coincidir con él (403).
    user_id: UUID | None = Field(default=None, json_schema_extra={"deprecated": True})


class PaymentStartResponse(BaseModel):
    id: UUID
    order_id: UUID
    amount: int
    status: PaymentStatus
    token: str
    url: str
