"""Autenticación y autorización del servidor gRPC (interceptor)."""

import asyncio
from collections import namedtuple

import grpc
import pytest

from app.grpc_server.interceptors import METHOD_PERMISSIONS, AuthInterceptor
from app.shared.security import ALL_PERMISSIONS, Permission, TokenVerifier
from tests.conftest import (
    JWT_AUDIENCE,
    JWT_ISSUER,
    JWT_KEY,
    Aborted,
    FakeContext,
    make_token,
)

CallDetails = namedtuple("CallDetails", "method invocation_metadata")
C = grpc.StatusCode

REACHED = object()


@pytest.fixture()
def interceptor():
    return AuthInterceptor(TokenVerifier(JWT_KEY, "HS256", issuer=JWT_ISSUER, audience=JWT_AUDIENCE))


def intercept(interceptor, method, metadata):
    """Devuelve 'REACHED' si la llamada llega al servicer, o (código, detalle) si se rechaza."""

    async def continuation(details):
        return REACHED

    async def run():
        handler = await interceptor.intercept_service(continuation, CallDetails(method, metadata))

        if handler is REACHED:
            return REACHED

        try:
            await handler.unary_unary(object(), FakeContext())
        except Aborted as aborted:
            return aborted.code, aborted.details

        raise AssertionError("el handler de rechazo no abortó la llamada")

    return asyncio.run(run())


def auth(token):
    return (("authorization", f"Bearer {token}"),)


GET_SUPPLIER = "/suppliers.v1.SupplierService/GetSupplier"


def test_valid_token_with_the_right_permission_reaches_the_servicer(interceptor):
    token = make_token(Permission.CATALOG_READ)

    assert intercept(interceptor, GET_SUPPLIER, auth(token)) is REACHED


def test_missing_metadata_is_unauthenticated(interceptor):
    assert intercept(interceptor, GET_SUPPLIER, ()) == (C.UNAUTHENTICATED, "Missing bearer token")
    assert intercept(interceptor, GET_SUPPLIER, None) == (C.UNAUTHENTICATED, "Missing bearer token")


@pytest.mark.parametrize("metadata", [
    (("authorization", "Basic abc"),),
    (("authorization", "Bearer"),),
    (("authorization", ""),),
    (("x-other", "Bearer abc"),),
])
def test_malformed_authorization_is_unauthenticated(interceptor, metadata):
    assert intercept(interceptor, GET_SUPPLIER, metadata)[0] == C.UNAUTHENTICATED


def test_metadata_key_is_case_insensitive(interceptor):
    token = make_token(Permission.CATALOG_READ)

    assert intercept(interceptor, GET_SUPPLIER, (("Authorization", f"Bearer {token}"),)) is REACHED


@pytest.mark.parametrize("token", [
    "no.es.un.jwt",
    make_token(Permission.CATALOG_READ, expires_in=-3600),                                         # expirado
    make_token(Permission.CATALOG_READ, key="otra-clave-distinta-0123456789-abcdefghijk"),         # firma falsa
    make_token(Permission.CATALOG_READ, aud="otro-servicio"),                                       # otra audiencia
    make_token(Permission.CATALOG_READ, iss="atacante"),                                            # otro emisor
])
def test_invalid_tokens_are_unauthenticated(interceptor, token):
    code, _ = intercept(interceptor, GET_SUPPLIER, auth(token))

    assert code == C.UNAUTHENTICATED


def test_valid_token_without_the_permission_is_permission_denied(interceptor):
    token = make_token(Permission.PURCHASES_READ)             # otro permiso

    code, details = intercept(interceptor, GET_SUPPLIER, auth(token))

    assert code == C.PERMISSION_DENIED
    assert details == "Missing permission: catalog:read"


def test_unknown_methods_are_denied_by_default(interceptor):
    token = make_token(*ALL_PERMISSIONS)

    assert intercept(interceptor, "/suppliers.v1.SupplierService/Nuevo", auth(token))[0] == C.PERMISSION_DENIED
    assert intercept(interceptor, "/otro.Servicio/Metodo", auth(token))[0] == C.PERMISSION_DENIED


def test_admin_role_can_call_everything(interceptor):
    token = make_token(scope=None, roles=["admin"])

    for method in METHOD_PERMISSIONS:
        assert intercept(interceptor, method, auth(token)) is REACHED


@pytest.mark.parametrize("method,required", sorted(METHOD_PERMISSIONS.items()))
def test_each_method_requires_exactly_its_permission(interceptor, method, required):
    allowed = make_token(required)
    others = make_token(*(p for p in Permission if p != required))

    assert intercept(interceptor, method, auth(allowed)) is REACHED
    assert intercept(interceptor, method, auth(others))[0] == C.PERMISSION_DENIED
    assert intercept(interceptor, method, ())[0] == C.UNAUTHENTICATED


def test_every_rpc_in_the_proto_has_a_permission(pb):
    """Si se añade un RPC al .proto sin declarar su permiso, esta prueba falla."""
    declared = {
        f"/{service.full_name}/{method.name}"
        for service in pb.DESCRIPTOR.services_by_name.values()
        for method in service.methods
    }

    assert declared == set(METHOD_PERMISSIONS)


def test_the_proto_exposes_exactly_the_specified_services_and_methods(pb):
    services = {name: [m.name for m in s.methods] for name, s in pb.DESCRIPTOR.services_by_name.items()}

    assert services == {
        "SupplierService": ["CreateSupplier", "GetSupplier", "ListSuppliers", "UpdateSupplier", "DeactivateSupplier"],
        "CatalogService": ["CreateProduct", "UpdateProduct", "GetProduct", "ListCatalog",
                           "CreateLotOffer", "UpdateLotOffer", "DeactivateLotOffer"],
        "PurchaseService": ["CreatePurchaseRequest", "GetPurchaseRequest", "ListPurchaseRequests",
                            "SendPurchaseRequest", "UpdatePurchaseStatus"],
    }


def test_write_operations_need_write_permissions_not_read(interceptor):
    """Un token de solo lectura (p. ej. el gateway del frontend) no puede modificar nada."""
    read_only = make_token(Permission.CATALOG_READ, Permission.PURCHASES_READ)
    writes = [m for m, p in METHOD_PERMISSIONS.items() if p in {
        Permission.CATALOG_WRITE, Permission.PURCHASES_WRITE, Permission.PURCHASES_SEND}]

    assert writes
    for method in writes:
        assert intercept(interceptor, method, auth(read_only))[0] == C.PERMISSION_DENIED
