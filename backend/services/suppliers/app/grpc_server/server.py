"""Construcción y arranque del servidor gRPC (`grpc.aio`)."""

import logging
from pathlib import Path

import grpc

from app.composition import get_notifier, get_token_verifier
from app.grpc_server.interceptors import AuthInterceptor
from app.grpc_server.runtime import ServiceProvider
from app.grpc_server.servicers.catalog_servicer import CatalogServicer
from app.grpc_server.servicers.purchase_servicer import PurchaseServicer
from app.grpc_server.servicers.supplier_servicer import SupplierServicer
from app.proto import suppliers_pb2_grpc as pb_grpc
from app.shared.config import Settings
from app.shared.database import SessionLocal
from app.shared.security import TokenVerifier

logger = logging.getLogger(__name__)


def build_credentials(settings: Settings) -> grpc.ServerCredentials | None:
    """Credenciales TLS del servidor, o None si no se configuró TLS.

    * `GRPC_TLS_CERT_FILE` + `GRPC_TLS_KEY_FILE`: cifra el canal (TLS).
    * `GRPC_TLS_CLIENT_CA_FILE`: además exige certificado de cliente (mTLS).
    TLS protege el canal; la autorización de cada llamada sigue siendo el JWT.
    """
    cert_file, key_file = settings.grpc_tls_cert_file, settings.grpc_tls_key_file

    if not cert_file and not key_file:
        return None

    if not (cert_file and key_file):
        raise RuntimeError("GRPC_TLS_CERT_FILE and GRPC_TLS_KEY_FILE must be set together")

    client_ca = (
        Path(settings.grpc_tls_client_ca_file).read_bytes()
        if settings.grpc_tls_client_ca_file
        else None
    )

    return grpc.ssl_server_credentials(
        [(Path(key_file).read_bytes(), Path(cert_file).read_bytes())],
        root_certificates=client_ca,
        require_client_auth=client_ca is not None,
    )


def create_server(
    provider: ServiceProvider,
    verifier: TokenVerifier,
    *,
    address: str,
    credentials: grpc.ServerCredentials | None = None,
) -> tuple[grpc.aio.Server, int]:
    """Crea el servidor con los tres servicios y el interceptor de autenticación.

    Devuelve (servidor, puerto enlazado). Con `address="127.0.0.1:0"` el sistema
    elige un puerto libre (útil en pruebas).
    """
    server = grpc.aio.server(interceptors=[AuthInterceptor(verifier)])

    pb_grpc.add_SupplierServiceServicer_to_server(SupplierServicer(provider), server)
    pb_grpc.add_CatalogServiceServicer_to_server(CatalogServicer(provider), server)
    pb_grpc.add_PurchaseServiceServicer_to_server(PurchaseServicer(provider), server)

    if credentials is not None:
        port = server.add_secure_port(address, credentials)
    else:
        port = server.add_insecure_port(address)

    if not port:
        raise RuntimeError(f"Could not bind the gRPC server to {address}")

    return server, port


async def start_grpc_server(settings: Settings) -> grpc.aio.Server:
    credentials = build_credentials(settings)

    server, port = create_server(
        ServiceProvider(SessionLocal, get_notifier),
        get_token_verifier(),
        address=f"{settings.grpc_host}:{settings.grpc_port}",
        credentials=credentials,
    )

    await server.start()

    if credentials is None:
        logger.warning(
            "gRPC server listening on port %s WITHOUT TLS (JWT is still required). "
            "Configure GRPC_TLS_CERT_FILE/GRPC_TLS_KEY_FILE outside local development.",
            port,
        )
    else:
        logger.info("gRPC server listening on port %s with TLS", port)

    return server
