from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.modules.communities.api.routes import (
    router as communities_router,
    user_communities_router,
)
from app.modules.catalog.api.routes import router as catalog_router
from app.modules.catalog.seed import seed_products
from app.modules.communities.seed import seed_communities
from app.modules.orders.api.routes import router as orders_router
from app.modules.payments.api.routes import router as payments_router
from app.shared.config import get_settings
from app.shared.database import SessionLocal
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    NotFoundError,
    PaymentGatewayError,
    PendingFeatureError,
    PermissionDeniedError,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Las tablas las crea Alembic (`alembic upgrade head`), no la aplicación.
    settings = get_settings()

    if settings.seed_communities:
        with SessionLocal() as db:
            seed_communities(db)

    if settings.seed_catalog:
        with SessionLocal() as db:
            seed_products(db)

    yield


app = FastAPI(
    title="Community Shopping API",
    description="API para gestionar compras comunitarias",
    version="0.1.0",
    lifespan=lifespan
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Solo desarrollo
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
    PaymentGatewayError: 502,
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


app.include_router(communities_router, prefix="/api/v1")
app.include_router(user_communities_router, prefix="/api/v1")
app.include_router(catalog_router, prefix="/api/v1")
app.include_router(orders_router, prefix="/api/v1")
app.include_router(payments_router, prefix="/api/v1")
