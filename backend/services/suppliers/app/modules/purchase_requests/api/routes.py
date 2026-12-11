from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_purchase_request_service, require_permission
from app.modules.purchase_requests.models.purchase_request import PurchaseRequestStatus
from app.modules.purchase_requests.schemas.purchase_request import (
    PurchaseRequestCreate,
    PurchaseRequestResponse,
    PurchaseStatusUpdate,
)
from app.modules.purchase_requests.services.purchase_request_service import (
    PurchaseItemInput,
    PurchaseRequestService,
)
from app.shared.schemas import error_responses
from app.shared.security import Permission

router = APIRouter(prefix="/purchase-requests", tags=["Solicitudes de compra"])


@router.post(
    "",
    response_model=PurchaseRequestResponse,
    status_code=201,
    operation_id="create_purchase_request",
    summary="Crear una solicitud de compra a un proveedor",
    description=(
        "Una solicitud se dirige a UN proveedor; para comprar a varios se crean "
        "solicitudes independientes. El cliente solo indica oferta y número de lotes: "
        "los precios y el total los calcula el backend con lo almacenado, y se "
        "guardan como snapshot. Nace en estado `DRAFT`."
    ),
    responses=error_responses(404, 409),
    dependencies=[Depends(require_permission(Permission.PURCHASES_WRITE))],
)
def create_purchase_request(
    data: PurchaseRequestCreate,
    service: PurchaseRequestService = Depends(get_purchase_request_service),
):
    request = service.create_purchase_request(
        supplier_id=data.supplier_id,
        source_order_id=data.source_order_id,
        delivery_address=data.delivery_address,
        contact_email=data.contact_email,
        items=[PurchaseItemInput(i.lot_offer_id, i.number_of_lots) for i in data.items],
    )

    return PurchaseRequestResponse.model_validate(request)


@router.get(
    "",
    response_model=list[PurchaseRequestResponse],
    operation_id="list_purchase_requests",
    summary="Listar solicitudes de compra",
    responses=error_responses(),
    dependencies=[Depends(require_permission(Permission.PURCHASES_READ))],
)
def list_purchase_requests(
    supplier_id: UUID | None = None,
    status: PurchaseRequestStatus | None = None,
    source_order_id: UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    service: PurchaseRequestService = Depends(get_purchase_request_service),
):
    requests = service.list_purchase_requests(
        supplier_id=supplier_id,
        status=status,
        source_order_id=source_order_id,
        limit=limit,
        offset=offset,
    )

    return [PurchaseRequestResponse.model_validate(r) for r in requests]


@router.get(
    "/{request_id}",
    response_model=PurchaseRequestResponse,
    operation_id="get_purchase_request",
    summary="Consultar una solicitud y sus detalles",
    responses=error_responses(404),
    dependencies=[Depends(require_permission(Permission.PURCHASES_READ))],
)
def get_purchase_request(
    request_id: UUID,
    service: PurchaseRequestService = Depends(get_purchase_request_service),
):
    return PurchaseRequestResponse.model_validate(service.get_purchase_request(request_id))


@router.patch(
    "/{request_id}/status",
    response_model=PurchaseRequestResponse,
    operation_id="update_purchase_request_status",
    summary="Actualizar el estado de una solicitud",
    description=(
        "Valida las transiciones. `SENT` y `FAILED` NO se pueden fijar a mano: los "
        "establece la operación de envío. `CONFIRMED`/`REJECTED` registran la "
        "respuesta del proveedor (no hay confirmaciones automáticas)."
    ),
    responses=error_responses(404, 409),
    dependencies=[Depends(require_permission(Permission.PURCHASES_WRITE))],
)
def update_purchase_request_status(
    request_id: UUID,
    data: PurchaseStatusUpdate,
    service: PurchaseRequestService = Depends(get_purchase_request_service),
):
    return PurchaseRequestResponse.model_validate(service.update_status(request_id, data.status))


@router.post(
    "/{request_id}/send",
    response_model=PurchaseRequestResponse,
    operation_id="send_purchase_request",
    summary="Enviar la solicitud al proveedor por correo",
    description=(
        "Envía el correo solo al invocar esta operación. Es seguro ante reintentos: si "
        "ya está `SENT` no se vuelve a enviar. Si el envío falla responde 502 y deja la "
        "solicitud en `FAILED` (reintentable). `SENT` no significa que el proveedor "
        "haya aceptado la compra."
    ),
    responses=error_responses(404, 409, 502),
    dependencies=[Depends(require_permission(Permission.PURCHASES_SEND))],
)
def send_purchase_request(
    request_id: UUID,
    service: PurchaseRequestService = Depends(get_purchase_request_service),
):
    return PurchaseRequestResponse.model_validate(service.send_purchase_request(request_id))
