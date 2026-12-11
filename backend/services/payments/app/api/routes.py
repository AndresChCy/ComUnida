from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.dependencies import get_payment_service
from app.shared.auth import Principal, get_principal, resolve_actor
from app.schemas.payment import PaymentCreate, PaymentStartResponse
from app.services.payment_service import PaymentService
from app.shared.schemas import error_responses

router = APIRouter(tags=["Payments"])


@router.post(
    "/payments",
    response_model=PaymentStartResponse,
    status_code=201,
    operation_id="start_payment",
    summary="Iniciar el pago de mi participación",
    responses=error_responses(401, 403, 404, 409, 422, 501, 502, 503)
)
def start_payment(
    data: PaymentCreate,
    service: PaymentService = Depends(get_payment_service),
    principal: Principal = Depends(get_principal)
):
    payer = resolve_actor(principal, data.user_id, "user_id")

    return service.start(data.model_copy(update={"user_id": payer}))


@router.api_route(
    "/payments/return",
    methods=["GET", "POST"],
    include_in_schema=False,
)
async def payment_return(
    request: Request,
    service: PaymentService = Depends(get_payment_service)
):
    """Adonde Transbank devuelve al navegador (no es parte del contrato JSON).

    Transbank usa POST con `token_ws` cuando la persona pagó o fue rechazada, y
    GET o POST con `TBK_TOKEN` / `TBK_ORDEN_COMPRA` si anuló o venció. Se lee el
    formulario a mano para no depender de `python-multipart`.
    """
    params = dict(request.query_params)
    body = (await request.body()).decode("utf-8", errors="ignore")
    params.update(dict(parse_qsl(body)))

    url = await run_in_threadpool(service.handle_return, params)

    return RedirectResponse(url, status_code=303)
