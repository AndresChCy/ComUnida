from uuid import UUID

from pydantic import BaseModel

from app.modules.payments.models.payment import PaymentStatus


class PaymentCreate(BaseModel):
    order_id: UUID
    user_id: UUID


class PaymentStartResponse(BaseModel):
    id: UUID
    order_id: UUID
    amount: int
    status: PaymentStatus
    token: str
    url: str
