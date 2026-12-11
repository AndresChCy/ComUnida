from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.modules.catalog.api.routes import router as catalog_router
from app.modules.communities.api.routes import (
    router as communities_router,
    user_communities_router,
)
from app.modules.communities.seed import seed_communities
from app.modules.orders.api.internal_routes import router as internal_router
from app.modules.orders.api.routes import router as orders_router
from app.shared.config import get_settings
from app.shared.database import SessionLocal
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    NotFoundError,
    ExternalServiceError,
    PendingFeatureError,
    PermissionDeniedError,
    ServiceUnavailableError,
)
from app.shared.auth import get_principal


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Falla al arrancar si falta configuración de Users/JWT o si el modo demo es inseguro.
    get_settings().validate_runtime()

    # Las tablas las crea Alembic (`alembic upgrade head`), no la aplicación.
    if get_settings().seed_communities:
        with SessionLocal() as db:
            seed_communities(db)

    yield


app = FastAPI(
    title="Community Shopping API",
    description="API para gestionar compras comunitarias",
    version="0.1.0",
    lifespan=lifespan
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_allowed_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Traducción de errores de dominio a HTTP (los servicios no conocen FastAPI).
_HTTP_STATUS_BY_ERROR = {
    NotFoundError: 404,
    ConflictError: 409,
    PermissionDeniedError: 403,
    BusinessRuleViolation: 422,
    PendingFeatureError: 501,
    ExternalServiceError: 503,
    ServiceUnavailableError: 503,
}


def _register_error_handler(error_type, status_code):
    async def handler(request: Request, exc):
        return JSONResponse(
            status_code=status_code,
            content={"detail": exc.message}
        )

    app.add_exception_handler(error_type, handler)


for _error_type, _status_code in _HTTP_STATUS_BY_ERROR.items():
    _register_error_handler(_error_type, _status_code)


@app.get("/", operation_id="root", summary="Estado del servicio", tags=["System"])
def root():
    return {"message": "Community Shopping API funcionando"}


@app.get("/health", operation_id="health", summary="Chequeo de salud", tags=["System"])
def health():
    return {"status": "ok"}


# Todo /api/v1 exige un JWT válido de Users (salvo modo demostración).
_AUTHENTICATED = [Depends(get_principal)]

app.include_router(communities_router, prefix="/api/v1", dependencies=_AUTHENTICATED)
app.include_router(user_communities_router, prefix="/api/v1", dependencies=_AUTHENTICATED)
app.include_router(orders_router, prefix="/api/v1", dependencies=_AUTHENTICATED)
app.include_router(catalog_router, prefix="/api/v1", dependencies=_AUTHENTICATED)

# API interna para el microservicio de pagos (secreto compartido; el gateway no la expone).
app.include_router(internal_router)
