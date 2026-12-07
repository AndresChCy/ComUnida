from uuid import UUID

from fastapi import APIRouter, Depends

from app.dependencies import get_order_service
from app.modules.orders.schemas.order import (
    OrderCreate,
    OrderResponse,
    OrderStatusUpdate,
    ParticipantAdd,
    ParticipantCreate,
    ParticipantResponse,
    QuoteRequest,
    QuoteResponse,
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
    responses=error_responses(403, 404, 501)
)
def create_order(
    data: OrderCreate,
    service: OrderService = Depends(get_order_service)
):
    return service.create_order(data)


@router.post(
    "/orders/quote",
    response_model=QuoteResponse,
    operation_id="quote_order",
    summary="Calcular cuánto costaría un pedido (sin crearlo)",
    responses=error_responses(404)
)
def quote_order(
    data: QuoteRequest,
    service: OrderService = Depends(get_order_service)
):
    return service.quote(data)


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
    operation_id="get_order",
    summary="Obtener un pedido",
    responses=error_responses(404)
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
    responses=error_responses(403, 404, 409, 501)
)
def change_order_status(
    order_id: UUID,
    data: OrderStatusUpdate,
    service: OrderService = Depends(get_order_service)
):
    return service.change_status(order_id, data)


@router.get(
    "/communities/{community_id}/orders",
    response_model=list[OrderResponse],
    operation_id="list_community_orders",
    summary="Listar los pedidos de una comunidad",
    responses=error_responses(404)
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
    responses=error_responses(403, 404, 409, 501)
)
def join_order(
    order_id: UUID,
    data: ParticipantCreate,
    service: OrderService = Depends(get_order_service)
):
    return service.join_order(order_id, data)


@router.patch(
    "/orders/{order_id}/participants/{user_id}",
    response_model=ParticipantResponse,
    operation_id="add_to_participation",
    summary="Sumar unidades a mi participación",
    responses=error_responses(403, 404, 409)
)
def add_to_participation(
    order_id: UUID,
    user_id: UUID,
    data: ParticipantAdd,
    service: OrderService = Depends(get_order_service)
):
    return service.add_to_participation(order_id, user_id, data)


@router.get(
    "/orders/{order_id}/participants",
    response_model=list[ParticipantResponse],
    operation_id="list_participants",
    summary="Listar los participantes de un pedido",
    responses=error_responses(404)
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
    responses=error_responses(404, 409)
)
def leave_order(
    order_id: UUID,
    user_id: UUID,
    service: OrderService = Depends(get_order_service)
):
    return service.leave_order(order_id, user_id)
