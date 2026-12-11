"""API interna de Orders para el microservicio de pagos.

No es parte del contrato público (`docs/openapi.yaml`) y el gateway NO la expone: solo la
llama el servicio de pagos, autenticado con el secreto compartido `INTERNAL_API_TOKEN` en la
cabecera `X-Internal-Token`. No debe exponerse fuera de la red interna.
"""

import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException

from app.dependencies import get_order_service
from app.modules.orders.schemas.internal import (
    PaymentPrepareRequest,
    PaymentPrepareResponse,
    PaymentSettleRequest,
)
from app.modules.orders.services.order_service import OrderService
from app.shared.config import get_settings


def require_internal_token(x_internal_token: str | None = Header(default=None)) -> None:
    expected = get_settings().internal_token()

    if not expected:
        raise HTTPException(status_code=503, detail="Internal API is not enabled")

    if x_internal_token is None or not hmac.compare_digest(
        x_internal_token.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Invalid internal token")


router = APIRouter(
    prefix="/internal/v1",
    tags=["Internal"],
    include_in_schema=False,
    dependencies=[Depends(require_internal_token)],
)


@router.post("/orders/{order_id}/payments/prepare", response_model=PaymentPrepareResponse)
def prepare_payment(
    order_id: UUID,
    data: PaymentPrepareRequest,
    service: OrderService = Depends(get_order_service),
):
    """Valida que la persona pueda pagar, aparta sus unidades y devuelve el monto.

    Errores: 404 (pedido, usuario o participación), 403 (no es miembro), 409 (pedido
    cerrado, reserva vencida, nada que pagar), 422 (pedido sin precio).
    """
    participant, amount = service.prepare_payment(order_id, data.user_id)

    return PaymentPrepareResponse(
        participant_id=participant.id,
        order_id=participant.order_id,
        user_id=participant.user_id,
        amount=amount,
    )


@router.post("/orders/{order_id}/payments/settle", status_code=204)
def settle_payment(
    order_id: UUID,
    data: PaymentSettleRequest,
    service: OrderService = Depends(get_order_service),
):
    """Registra en la participación el resultado de un pago (aprobado o no)."""
    service.settle_payment(order_id, data.user_id, data.amount, data.approved)
