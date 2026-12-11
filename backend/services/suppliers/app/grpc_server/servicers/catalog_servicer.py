from app.grpc_server import converters
from app.grpc_server.errors import handle_errors
from app.grpc_server.runtime import ServiceProvider
from app.proto import suppliers_pb2 as pb
from app.proto import suppliers_pb2_grpc as pb_grpc
from app.shared.validation import parse_uuid

_PRODUCT_UPDATABLE = ("name", "description", "category", "brand", "is_active")
_OFFER_UPDATABLE = (
    "quantity", "unit_of_measure", "unit_content", "content_unit",
    "total_price", "currency", "is_active",
)


class CatalogServicer(pb_grpc.CatalogServiceServicer):
    """Solo traduce mensajes: toda la lógica está en `CatalogService`."""

    def __init__(self, provider: ServiceProvider) -> None:
        self._provider = provider

    @handle_errors
    async def CreateProduct(self, request, context):
        supplier_id = parse_uuid(request.supplier_id, "supplier_id")

        return await self._provider.run(
            lambda services: converters.product_to_pb(
                services.catalog.create_product(
                    supplier_id,
                    name=request.name,
                    description=converters.optional_field(request, "description"),
                    category=converters.optional_field(request, "category"),
                    brand=converters.optional_field(request, "brand"),
                )
            )
        )

    @handle_errors
    async def UpdateProduct(self, request, context):
        product_id = parse_uuid(request.id, "id")
        changes = converters.present_fields(request, _PRODUCT_UPDATABLE)

        return await self._provider.run(
            lambda services: converters.product_to_pb(
                services.catalog.update_product(product_id, changes)
            )
        )

    @handle_errors
    async def GetProduct(self, request, context):
        product_id = parse_uuid(request.id, "id")

        return await self._provider.run(
            lambda services: converters.product_to_pb(
                services.catalog.get_product(product_id, include_inactive=request.include_inactive)
            )
        )

    @handle_errors
    async def ListCatalog(self, request, context):
        supplier_id = converters.optional_field(request, "supplier_id")

        if supplier_id is not None:
            supplier_id = parse_uuid(supplier_id, "supplier_id")

        def operation(services):
            views = services.catalog.list_catalog(
                supplier_id=supplier_id,
                category=converters.optional_field(request, "category"),
                name=converters.optional_field(request, "name"),
                include_inactive=request.include_inactive,
                limit=request.limit,
                offset=request.offset,
            )

            return pb.ListCatalogResponse(products=[converters.product_to_pb(v) for v in views])

        return await self._provider.run(operation)

    @handle_errors
    async def CreateLotOffer(self, request, context):
        product_id = parse_uuid(request.product_id, "product_id")

        return await self._provider.run(
            lambda services: converters.offer_to_pb(
                services.catalog.create_offer(
                    product_id,
                    quantity=request.quantity,
                    unit_of_measure=request.unit_of_measure,
                    unit_content=converters.optional_field(request, "unit_content"),
                    content_unit=converters.optional_field(request, "content_unit"),
                    total_price=request.total_price,
                    currency=converters.optional_field(request, "currency"),
                )
            )
        )

    @handle_errors
    async def UpdateLotOffer(self, request, context):
        offer_id = parse_uuid(request.id, "id")
        changes = converters.present_fields(request, _OFFER_UPDATABLE)

        return await self._provider.run(
            lambda services: converters.offer_to_pb(
                services.catalog.update_offer(offer_id, changes)
            )
        )

    @handle_errors
    async def DeactivateLotOffer(self, request, context):
        offer_id = parse_uuid(request.id, "id")

        return await self._provider.run(
            lambda services: converters.offer_to_pb(
                services.catalog.deactivate_offer(offer_id)
            )
        )
