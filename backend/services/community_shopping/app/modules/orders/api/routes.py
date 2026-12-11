from uuid import UUID

from fastapi import APIRouter, Depends

from app.dependencies import get_order_service
from app.shared.auth import Principal, ensure_self, get_principal, resolve_actor
from app.modules.orders.schemas.purchase import (
    PurchaseRequestCreate,
    PurchaseRequestResponse,
    PurchaseRequestSend,
)
from app.modules.orders.schemas.order import (
    OrderCreate,
    OrderResponse,
    OrderStatusUpdate,
    ParticipantCreate,
    ParticipantResponse,
)
from app.modules.orders.services.order_service import OrderService
from app.shared.schemas import error_responses

router = APIRouter(tags=["Orders"])


@router.post(
    "/orders",
    response_model=OrderResponse,
    status_code=201,
    operation_id="create_order",
    summary="Crear un pedido grupal",
    responses=error_responses(401, 403, 404, 503)
)
def create_order(
    data: OrderCreate,
    service: OrderService = Depends(get_order_service),
    principal: Principal = Depends(get_principal)
):
    creator = resolve_actor(principal, data.created_by, "created_by")

    return service.create_order(data.model_copy(update={"created_by": creator}))


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
    operation_id="get_order",
    summary="Obtener un pedido",
    responses=error_responses(401, 404)
)
def get_order(
    order_id: UUID,
    service: OrderService = Depends(get_order_service)
):
    return service.get_order(order_id)


@router.patch(
    "/orders/{order_id}/status",
    response_model=OrderResponse,
    operation_id="change_order_status",
    summary="Cambiar el estado de un pedido",
    responses=error_responses(401, 403, 404, 409, 503)
)
def change_order_status(
    order_id: UUID,
    data: OrderStatusUpdate,
    service: OrderService = Depends(get_order_service),
    principal: Principal = Depends(get_principal)
):
    actor = resolve_actor(principal, data.user_id, "user_id")

    return service.change_status(order_id, data.model_copy(update={"user_id": actor}))


@router.get(
    "/communities/{community_id}/orders",
    response_model=list[OrderResponse],
    operation_id="list_community_orders",
    summary="Listar los pedidos de una comunidad",
    responses=error_responses(401, 404)
)
def list_community_orders(
    community_id: UUID,
    service: OrderService = Depends(get_order_service)
):
    return service.list_community_orders(community_id)


@router.post(
    "/orders/{order_id}/participants",
    response_model=ParticipantResponse,
    status_code=201,
    operation_id="join_order",
    summary="Participar en un pedido",
    responses=error_responses(401, 403, 404, 409, 503)
)
def join_order(
    order_id: UUID,
    data: ParticipantCreate,
    service: OrderService = Depends(get_order_service),
    principal: Principal = Depends(get_principal)
):
    participant = resolve_actor(principal, data.user_id, "user_id")

    return service.join_order(order_id, data.model_copy(update={"user_id": participant}))


@router.get(
    "/orders/{order_id}/participants",
    response_model=list[ParticipantResponse],
    operation_id="list_participants",
    summary="Listar los participantes de un pedido",
    responses=error_responses(401, 404)
)
def list_participants(
    order_id: UUID,
    service: OrderService = Depends(get_order_service)
):
    return service.list_participants(order_id)


@router.delete(
    "/orders/{order_id}/participants/{user_id}",
    response_model=ParticipantResponse,
    operation_id="leave_order",
    summary="Retirarse de un pedido",
    description="Cada usuario solo puede retirarse a sí mismo (403 si no).",
    responses=error_responses(401, 403, 404, 409)
)
def leave_order(
    order_id: UUID,
    user_id: UUID,
    service: OrderService = Depends(get_order_service),
    principal: Principal = Depends(get_principal)
):
    ensure_self(principal, user_id)

    return service.leave_order(order_id, user_id)


@router.post(
    "/orders/{order_id}/purchase-requests",
    response_model=PurchaseRequestResponse,
    status_code=201,
    operation_id="create_order_purchase_request",
    summary="Crear una solicitud de compra al proveedor para un pedido cerrado",
    responses=error_responses(401, 403, 404, 409, 501, 503)
)
def create_order_purchase_request(
    order_id: UUID,
    data: PurchaseRequestCreate,
    service: OrderService = Depends(get_order_service),
    principal: Principal = Depends(get_principal)
):
    actor = resolve_actor(principal, data.user_id, "user_id")

    return PurchaseRequestResponse.model_validate(
        service.create_purchase_request(order_id, data.model_copy(update={"user_id": actor}))
    )


@router.get(
    "/orders/{order_id}/purchase-requests",
    response_model=list[PurchaseRequestResponse],
    operation_id="list_order_purchase_requests",
    summary="Listar las solicitudes de compra de un pedido",
    responses=error_responses(401, 404, 501, 503)
)
def list_order_purchase_requests(
    order_id: UUID,
    service: OrderService = Depends(get_order_service)
):
    return [
        PurchaseRequestResponse.model_validate(request)
        for request in service.list_purchase_requests(order_id)
    ]


@router.post(
    "/orders/{order_id}/purchase-requests/{request_id}/send",
    response_model=PurchaseRequestResponse,
    operation_id="send_order_purchase_request",
    summary="Enviar al proveedor una solicitud de compra del pedido",
    responses=error_responses(401, 403, 404, 409, 501, 503)
)
def send_order_purchase_request(
    order_id: UUID,
    request_id: UUID,
    data: PurchaseRequestSend,
    service: OrderService = Depends(get_order_service),
    principal: Principal = Depends(get_principal)
):
    actor = resolve_actor(principal, data.user_id, "user_id")

    return PurchaseRequestResponse.model_validate(
        service.send_purchase_request(order_id, request_id, data.model_copy(update={"user_id": actor}))
    )
