"""Servidor gRPC REAL (`grpc.aio`) en proceso: red, serialización e interceptor juntos.

Requieren `grpcio` (y el código generado desde el .proto). Se ejecutan con:

    pytest -m grpc_server
"""

import asyncio

import grpc
import pytest

from app.grpc_server.server import create_server
from app.shared.security import Permission, TokenVerifier
from tests.conftest import JWT_AUDIENCE, JWT_ISSUER, JWT_KEY, make_token

pytestmark = pytest.mark.grpc_server


def serve(provider, scenario):
    """Levanta un servidor real en un puerto libre y ejecuta `scenario(channel)`."""

    async def main():
        verifier = TokenVerifier(JWT_KEY, "HS256", issuer=JWT_ISSUER, audience=JWT_AUDIENCE)
        server, port = create_server(provider, verifier, address="127.0.0.1:0")
        await server.start()

        try:
            async with grpc.aio.insecure_channel(f"127.0.0.1:{port}") as channel:
                return await scenario(channel)
        finally:
            await server.stop(None)

    return asyncio.run(main())


def metadata(*permissions):
    return (("authorization", f"Bearer {make_token(*permissions)}"),)


def test_end_to_end_over_the_network(pb, provider, notifier):
    from app.proto import suppliers_pb2_grpc as pb_grpc

    everything = metadata(*Permission)

    async def scenario(channel):
        suppliers = pb_grpc.SupplierServiceStub(channel)
        catalog = pb_grpc.CatalogServiceStub(channel)
        purchases = pb_grpc.PurchaseServiceStub(channel)

        supplier = await suppliers.CreateSupplier(
            pb.CreateSupplierRequest(name="Mayorista Sur", email="ventas@mayoristasur.cl"), metadata=everything)
        product = await catalog.CreateProduct(
            pb.CreateProductRequest(supplier_id=supplier.id, name="Arroz grado 1", brand="Tucapel"), metadata=everything)
        offer = await catalog.CreateLotOffer(
            pb.CreateLotOfferRequest(product_id=product.id, quantity=10, unit_of_measure="bolsa",
                                     unit_content="1", content_unit="kg", total_price="8000"),
            metadata=everything)
        request = await purchases.CreatePurchaseRequest(
            pb.CreatePurchaseRequestRequest(
                supplier_id=supplier.id, delivery_address="Av. Los Carrera 1234", contact_email="c@comunidad.cl",
                items=[pb.PurchaseItemInput(lot_offer_id=offer.id, number_of_lots=3)]),
            metadata=everything)
        sent = await purchases.SendPurchaseRequest(pb.SendPurchaseRequestRequest(id=request.id), metadata=everything)

        return request, sent

    request, sent = serve(provider, scenario)

    assert request.total_price == "24000.00"
    assert sent.status == pb.PURCHASE_REQUEST_STATUS_SENT
    assert len(notifier.sent) == 1


def test_calls_without_a_token_are_rejected_before_reaching_the_service(pb, provider):
    from app.proto import suppliers_pb2_grpc as pb_grpc

    async def scenario(channel):
        stub = pb_grpc.SupplierServiceStub(channel)

        with pytest.raises(grpc.aio.AioRpcError) as raised:
            await stub.ListSuppliers(pb.ListSuppliersRequest())

        return raised.value

    error = serve(provider, scenario)

    assert error.code() == grpc.StatusCode.UNAUTHENTICATED


def test_calls_without_the_permission_are_denied(pb, provider):
    from app.proto import suppliers_pb2_grpc as pb_grpc

    async def scenario(channel):
        stub = pb_grpc.SupplierServiceStub(channel)

        with pytest.raises(grpc.aio.AioRpcError) as raised:
            await stub.CreateSupplier(
                pb.CreateSupplierRequest(name="X", email="x@x.cl"),
                metadata=metadata(Permission.CATALOG_READ))        # solo lectura

        return raised.value

    error = serve(provider, scenario)

    assert error.code() == grpc.StatusCode.PERMISSION_DENIED


def test_domain_errors_travel_as_grpc_status_codes(pb, provider):
    from app.proto import suppliers_pb2_grpc as pb_grpc

    async def scenario(channel):
        stub = pb_grpc.SupplierServiceStub(channel)

        with pytest.raises(grpc.aio.AioRpcError) as raised:
            await stub.GetSupplier(
                pb.GetSupplierRequest(id="00000000-0000-0000-0000-000000000001"),
                metadata=metadata(Permission.CATALOG_READ))

        return raised.value

    error = serve(provider, scenario)

    assert error.code() == grpc.StatusCode.NOT_FOUND
    assert error.details() == "Supplier not found"
