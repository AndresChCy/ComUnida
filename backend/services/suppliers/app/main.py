import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.composition import get_token_verifier
from app.modules.catalog.api.routes import router as catalog_router
from app.modules.purchase_requests.api.routes import router as purchase_requests_router
from app.modules.suppliers.api.routes import router as suppliers_router
from app.shared.config import get_settings
from app.shared.exceptions import (
    AuthenticationError,
    BusinessRuleViolation,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    PermissionDeniedError,
)

settings = get_settings()

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ciclo de vida de los DOS servidores (REST + gRPC) en un solo proceso.

    uvicorn arranca y detiene el REST; aquí se arranca el servidor gRPC en el
    mismo bucle de eventos y se detiene con gracia al cerrar el proceso.
    """
    # Sin clave JWT el servicio NO arranca (nunca corre sin autenticación).
    get_token_verifier()

    grpc_server = None

    if settings.grpc_enabled:
        # Import diferido: el código generado desde el .proto solo se exige si
        # el servidor gRPC está habilitado.
        from app.grpc_server.server import start_grpc_server

        grpc_server = await start_grpc_server(settings)

    try:
        yield
    finally:
        if grpc_server is not None:
            logger.info("Stopping gRPC server (grace %ss)", settings.grpc_shutdown_grace)
            await grpc_server.stop(settings.grpc_shutdown_grace)


# Esta API es PRIVADA: no se publica a Internet ni se consume desde el navegador,
# por eso no hay CORS. El frontend accede mediante un gateway/backend de acceso.
# La documentación interactiva se desactiva en producción.
_docs = None if settings.is_production else "/docs"

app = FastAPI(
    title="Suppliers API",
    description=(
        "Microservicio de proveedores mayoristas, catálogo de lotes y solicitudes de compra. "
        "Interfaz HTTP privada (REST); la comunicación entre microservicios usa gRPC. "
        "Toda ruta exige un JWT con el permiso correspondiente."
    ),
    version="0.1.0",
    lifespan=lifespan,
    docs_url=_docs,
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)

_STATUS_BY_ERROR = {
    AuthenticationError: 401,
    PermissionDeniedError: 403,
    NotFoundError: 404,
    ConflictError: 409,
    BusinessRuleViolation: 422,
    ExternalServiceError: 502,
}


def _register_domain_error(error_type: type, status_code: int) -> None:
    async def handler(_: Request, exc) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None

        return JSONResponse(
            status_code=status_code,
            content={"detail": exc.message},
            headers=headers,
        )

    app.add_exception_handler(error_type, handler)


for _error_type, _status_code in _STATUS_BY_ERROR.items():
    _register_domain_error(_error_type, _status_code)


@app.get("/health", tags=["Salud"], operation_id="health", summary="Estado del servicio")
def health():
    return {"status": "ok"}


API_PREFIX = "/api/v1"

app.include_router(suppliers_router, prefix=API_PREFIX)
app.include_router(catalog_router, prefix=API_PREFIX)
app.include_router(purchase_requests_router, prefix=API_PREFIX)
