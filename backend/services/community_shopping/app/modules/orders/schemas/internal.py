"""Esquemas de la API interna que consume el microservicio de pagos."""

from uuid import UUID

from pydantic import BaseModel, Field


class PaymentPrepareRequest(BaseModel):
    user_id: UUID


class PaymentPrepareResponse(BaseModel):
    """Lo que hay que cobrarle a una persona ahora, en pesos enteros."""

    participant_id: UUID
    order_id: UUID
    user_id: UUID
    amount: int


class PaymentSettleRequest(BaseModel):
    user_id: UUID
    amount: int = Field(gt=0, description="Monto del pago resuelto, en pesos enteros.")
    approved: bool
