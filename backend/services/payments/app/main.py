from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router as payments_router
from app.shared.config import get_settings
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    NotFoundError,
    OrdersServiceUnavailableError,
    PaymentGatewayError,
    PendingFeatureError,
    PermissionDeniedError,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Falla al arrancar si falta la clave pública de Users o el secreto interno.
    get_settings().validate_runtime()

    yield


app = FastAPI(
    title="Payments API",
    description="Microservicio de pagos (Webpay Plus) de ComUnida",
    version="0.1.0",
    lifespan=lifespan,
)

if get_settings().cors_allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(get_settings().cors_allowed_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Traducción de errores de dominio a HTTP (los servicios no conocen FastAPI).
# Los errores de community_shopping (403/404/409/422/501) se propagan con su
# mismo código para que el frontend vea lo mismo que antes de la separación.
_HTTP_STATUS_BY_ERROR = {
    NotFoundError: 404,
    ConflictError: 409,
    PermissionDeniedError: 403,
    BusinessRuleViolation: 422,
    PendingFeatureError: 501,
    PaymentGatewayError: 502,
    OrdersServiceUnavailableError: 503,
}


def _register_error_handler(error_type, status_code):
    async def handler(request: Request, exc):
        return JSONResponse(status_code=status_code, content={"detail": exc.message})

    app.add_exception_handler(error_type, handler)


for _error_type, _status_code in _HTTP_STATUS_BY_ERROR.items():
    _register_error_handler(_error_type, _status_code)


@app.get("/", operation_id="root", summary="Estado del servicio", tags=["System"])
def root():
    return {"message": "Payments API funcionando"}


@app.get("/health", operation_id="health", summary="Chequeo de salud", tags=["System"])
def health():
    return {"status": "ok"}


app.include_router(payments_router, prefix="/api/v1")
