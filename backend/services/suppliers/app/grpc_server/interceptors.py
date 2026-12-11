"""Autenticación y autorización centralizadas para TODOS los métodos gRPC.

Cada llamada debe traer `authorization: Bearer <jwt>` en la metadata. El
interceptor valida el token (misma `TokenVerifier` que REST) y comprueba que
tenga el permiso de ese método. Si no, la llamada se rechaza ANTES de llegar al
servicer. Estar dentro de la red de Docker no concede acceso.

Los métodos que no figuran en `METHOD_PERMISSIONS` se deniegan por defecto: al
añadir un RPC nuevo hay que declarar su permiso (hay una prueba que lo verifica).
"""

import logging
from collections.abc import Mapping, Sequence

import grpc

from app.shared.exceptions import AuthenticationError, PermissionDeniedError
from app.shared.security import Permission, TokenVerifier, parse_bearer

logger = logging.getLogger(__name__)

PACKAGE = "suppliers.v1"

METHOD_PERMISSIONS: Mapping[str, Permission] = {
    # SupplierService
    f"/{PACKAGE}.SupplierService/CreateSupplier": Permission.CATALOG_WRITE,
    f"/{PACKAGE}.SupplierService/GetSupplier": Permission.CATALOG_READ,
    f"/{PACKAGE}.SupplierService/ListSuppliers": Permission.CATALOG_READ,
    f"/{PACKAGE}.SupplierService/UpdateSupplier": Permission.CATALOG_WRITE,
    f"/{PACKAGE}.SupplierService/DeactivateSupplier": Permission.CATALOG_WRITE,
    # CatalogService
    f"/{PACKAGE}.CatalogService/CreateProduct": Permission.CATALOG_WRITE,
    f"/{PACKAGE}.CatalogService/UpdateProduct": Permission.CATALOG_WRITE,
    f"/{PACKAGE}.CatalogService/GetProduct": Permission.CATALOG_READ,
    f"/{PACKAGE}.CatalogService/ListCatalog": Permission.CATALOG_READ,
    f"/{PACKAGE}.CatalogService/CreateLotOffer": Permission.CATALOG_WRITE,
    f"/{PACKAGE}.CatalogService/UpdateLotOffer": Permission.CATALOG_WRITE,
    f"/{PACKAGE}.CatalogService/DeactivateLotOffer": Permission.CATALOG_WRITE,
    # PurchaseService
    f"/{PACKAGE}.PurchaseService/CreatePurchaseRequest": Permission.PURCHASES_WRITE,
    f"/{PACKAGE}.PurchaseService/GetPurchaseRequest": Permission.PURCHASES_READ,
    f"/{PACKAGE}.PurchaseService/ListPurchaseRequests": Permission.PURCHASES_READ,
    f"/{PACKAGE}.PurchaseService/SendPurchaseRequest": Permission.PURCHASES_SEND,
    f"/{PACKAGE}.PurchaseService/UpdatePurchaseStatus": Permission.PURCHASES_WRITE,
}


def _rejecting_handler(code: grpc.StatusCode, message: str):
    """Handler que responde con un error sin ejecutar ningún servicer."""

    async def reject(request, context):
        await context.abort(code, message)

    return grpc.unary_unary_rpc_method_handler(reject)


class AuthInterceptor(grpc.aio.ServerInterceptor):
    def __init__(
        self,
        verifier: TokenVerifier,
        permissions: Mapping[str, Permission] = METHOD_PERMISSIONS,
    ) -> None:
        self._verifier = verifier
        self._permissions = permissions

    async def intercept_service(self, continuation, handler_call_details):
        method = handler_call_details.method

        try:
            principal = self._verifier.verify(self._token(handler_call_details.invocation_metadata))

            required = self._permissions.get(method)

            if required is None:
                raise PermissionDeniedError("Method is not authorized")

            principal.require(required)
        except AuthenticationError as error:
            logger.warning("gRPC %s rejected: unauthenticated (%s)", method, error.message)
            return _rejecting_handler(grpc.StatusCode.UNAUTHENTICATED, error.message)
        except PermissionDeniedError as error:
            logger.warning("gRPC %s rejected: permission denied (%s)", method, error.message)
            return _rejecting_handler(grpc.StatusCode.PERMISSION_DENIED, error.message)

        logger.debug("gRPC %s authorized for %s", method, principal.subject)

        return await continuation(handler_call_details)

    @staticmethod
    def _token(metadata: Sequence[tuple[str, str | bytes]] | None) -> str:
        for key, value in metadata or ():
            if key.lower() == "authorization" and isinstance(value, str):
                token = parse_bearer(value)

                if token:
                    return token

                break

        raise AuthenticationError("Missing bearer token")
