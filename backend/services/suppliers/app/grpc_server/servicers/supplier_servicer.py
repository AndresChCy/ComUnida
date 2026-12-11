from uuid import UUID

from app.grpc_server import converters
from app.grpc_server.errors import handle_errors
from app.grpc_server.runtime import ServiceProvider
from app.proto import suppliers_pb2 as pb
from app.proto import suppliers_pb2_grpc as pb_grpc
from app.shared.validation import parse_uuid

_UPDATABLE = ("name", "email", "rut", "phone", "address", "is_active")


class SupplierServicer(pb_grpc.SupplierServiceServicer):
    """Solo traduce mensajes: toda la lógica está en `SupplierService`."""

    def __init__(self, provider: ServiceProvider) -> None:
        self._provider = provider

    @handle_errors
    async def CreateSupplier(self, request, context):
        return await self._provider.run(
            lambda services: converters.supplier_to_pb(
                services.suppliers.create_supplier(
                    name=request.name,
                    email=request.email,
                    rut=converters.optional_field(request, "rut"),
                    phone=converters.optional_field(request, "phone"),
                    address=converters.optional_field(request, "address"),
                )
            )
        )

    @handle_errors
    async def GetSupplier(self, request, context):
        supplier_id: UUID = parse_uuid(request.id, "id")

        return await self._provider.run(
            lambda services: converters.supplier_to_pb(services.suppliers.get_supplier(supplier_id))
        )

    @handle_errors
    async def ListSuppliers(self, request, context):
        def operation(services):
            suppliers = services.suppliers.list_suppliers(
                include_inactive=request.include_inactive,
                limit=request.limit,
                offset=request.offset,
            )

            return pb.ListSuppliersResponse(
                suppliers=[converters.supplier_to_pb(s) for s in suppliers]
            )

        return await self._provider.run(operation)

    @handle_errors
    async def UpdateSupplier(self, request, context):
        supplier_id = parse_uuid(request.id, "id")
        changes = converters.present_fields(request, _UPDATABLE)

        return await self._provider.run(
            lambda services: converters.supplier_to_pb(
                services.suppliers.update_supplier(supplier_id, changes)
            )
        )

    @handle_errors
    async def DeactivateSupplier(self, request, context):
        supplier_id = parse_uuid(request.id, "id")

        return await self._provider.run(
            lambda services: converters.supplier_to_pb(
                services.suppliers.deactivate_supplier(supplier_id)
            )
        )
