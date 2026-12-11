"""Traducción de errores de dominio a códigos de estado gRPC.

Contraparte gRPC de los manejadores de excepciones de `app/main.py`: ambas
interfaces traducen los MISMOS errores de dominio. Cualquier otra excepción se
registra en el log y al cliente solo le llega INTERNAL, sin detalles.
"""

import functools
import logging

import grpc

from app.shared.exceptions import (
    AuthenticationError,
    BusinessRuleViolation,
    ConflictError,
    DomainError,
    ExternalServiceError,
    NotFoundError,
    PermissionDeniedError,
)

logger = logging.getLogger(__name__)

_CODES = (
    (AuthenticationError, grpc.StatusCode.UNAUTHENTICATED),
    (PermissionDeniedError, grpc.StatusCode.PERMISSION_DENIED),
    (NotFoundError, grpc.StatusCode.NOT_FOUND),
    (ConflictError, grpc.StatusCode.FAILED_PRECONDITION),
    (BusinessRuleViolation, grpc.StatusCode.INVALID_ARGUMENT),
    (ExternalServiceError, grpc.StatusCode.UNAVAILABLE),
)


def status_for(error: DomainError) -> grpc.StatusCode:
    for error_type, code in _CODES:
        if isinstance(error, error_type):
            return code

    return grpc.StatusCode.INTERNAL


def handle_errors(method):
    """Decorador de los métodos de un servicer: errores de dominio -> estado gRPC."""

    @functools.wraps(method)
    async def wrapper(self, request, context):
        try:
            return await method(self, request, context)
        except DomainError as error:
            code = status_for(error)
            await context.abort(code, error.message or code.name)
        except Exception:
            # Incluye errores de base de datos, bugs, etc.: nunca se filtran.
            logger.exception("Unhandled error in gRPC method %s", method.__name__)
            await context.abort(grpc.StatusCode.INTERNAL, "Internal server error")

    return wrapper
