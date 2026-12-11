from app.grpc_server import converters
from app.grpc_server.errors import handle_errors
from app.grpc_server.runtime import ServiceProvider
from app.modules.purchase_requests.services.purchase_request_service import PurchaseItemInput
from app.proto import suppliers_pb2 as pb
from app.proto import suppliers_pb2_grpc as pb_grpc
from app.shared.validation import parse_uuid


class PurchaseServicer(pb_grpc.PurchaseServiceServicer):
    """Solo traduce mensajes: toda la lógica está en `PurchaseRequestService`."""

    def __init__(self, provider: ServiceProvider) -> None:
        self._provider = provider

    @handle_errors
    async def CreatePurchaseRequest(self, request, context):
        supplier_id = parse_uuid(request.supplier_id, "supplier_id")
        source_order_id = converters.optional_field(request, "source_order_id")
        items = [
            PurchaseItemInput(lot_offer_id=item.lot_offer_id, number_of_lots=item.number_of_lots)
            for item in request.items
        ]

        return await self._provider.run(
            lambda services: converters.purchase_request_to_pb(
                services.purchases.create_purchase_request(
                    supplier_id=supplier_id,
                    source_order_id=source_order_id,
                    delivery_address=request.delivery_address,
                    contact_email=request.contact_email,
                    items=items,
                )
            )
        )

    @handle_errors
    async def GetPurchaseRequest(self, request, context):
        request_id = parse_uuid(request.id, "id")

        return await self._provider.run(
            lambda services: converters.purchase_request_to_pb(
                services.purchases.get_purchase_request(request_id)
            )
        )

    @handle_errors
    async def ListPurchaseRequests(self, request, context):
        supplier_id = converters.optional_field(request, "supplier_id")

        if supplier_id is not None:
            supplier_id = parse_uuid(supplier_id, "supplier_id")

        status = None

        if request.HasField("status"):
            status = converters.status_from_pb(request.status)

        def operation(services):
            requests = services.purchases.list_purchase_requests(
                supplier_id=supplier_id,
                status=status,
                source_order_id=converters.optional_field(request, "source_order_id"),
                limit=request.limit,
                offset=request.offset,
            )

            return pb.ListPurchaseRequestsResponse(
                purchase_requests=[converters.purchase_request_to_pb(r) for r in requests]
            )

        return await self._provider.run(operation)

    @handle_errors
    async def SendPurchaseRequest(self, request, context):
        request_id = parse_uuid(request.id, "id")

        return await self._provider.run(
            lambda services: converters.purchase_request_to_pb(
                services.purchases.send_purchase_request(request_id)
            )
        )

    @handle_errors
    async def UpdatePurchaseStatus(self, request, context):
        request_id = parse_uuid(request.id, "id")
        status = converters.status_from_pb(request.status)

        return await self._provider.run(
            lambda services: converters.purchase_request_to_pb(
                services.purchases.update_status(request_id, status)
            )
        )
