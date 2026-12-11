"""Excepciones de dominio y su traducción a respuestas HTTP."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi_users import exceptions as fu_exceptions

logger = logging.getLogger(__name__)


class DomainError(Exception):
    """Error de negocio con código estable (``detail``) y estado HTTP."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "BAD_REQUEST"

    def __init__(self, code: str | None = None) -> None:
        if code:
            self.code = code
        super().__init__(self.code)


class RutAlreadyExists(DomainError):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "USER_RUT_ALREADY_EXISTS"


class UserNotFound(DomainError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "USER_NOT_FOUND"


class ForbiddenError(DomainError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FORBIDDEN"


class CannotRevokeOwnAccess(DomainError):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "ADMIN_CANNOT_REVOKE_OWN_ACCESS"


class RoleNotFound(DomainError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "ROLE_NOT_FOUND"


class RoleAlreadyExists(DomainError):
    status_code = status.HTTP_409_CONFLICT
    code = "ROLE_ALREADY_EXISTS"


class ErasureRequestNotFound(DomainError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "ERASURE_REQUEST_NOT_FOUND"


class ErasureRequestAlreadyOpen(DomainError):
    status_code = status.HTTP_409_CONFLICT
    code = "ERASURE_REQUEST_ALREADY_OPEN"


class ErasureRequestNotPending(DomainError):
    status_code = status.HTTP_409_CONFLICT
    code = "ERASURE_REQUEST_NOT_PENDING"


class ErasureExtensionNotAllowed(DomainError):
    status_code = status.HTTP_409_CONFLICT
    code = "ERASURE_EXTENSION_ALREADY_USED"


class ReauthenticationFailed(DomainError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "REAUTHENTICATION_FAILED"


class CannotProcessOwnRequest(DomainError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "CANNOT_PROCESS_OWN_REQUEST"


class FourEyesRequired(DomainError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FOUR_EYES_REQUIRED"


class ErasureConfirmationMismatch(DomainError):
    status_code = status.HTTP_400_BAD_REQUEST
    code = "ERASURE_CONFIRMATION_MISMATCH"


class CannotEraseLastAdmin(DomainError):
    status_code = status.HTTP_409_CONFLICT
    code = "CANNOT_ERASE_LAST_ADMIN"


def _json(status_code: int, detail: Any) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail})


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError) -> JSONResponse:
        return _json(exc.status_code, exc.code)

    @app.exception_handler(fu_exceptions.UserAlreadyExists)
    async def _user_exists(
        _: Request, __: fu_exceptions.UserAlreadyExists
    ) -> JSONResponse:
        return _json(status.HTTP_400_BAD_REQUEST, "USER_ALREADY_EXISTS")

    @app.exception_handler(fu_exceptions.InvalidPasswordException)
    async def _bad_password(
        _: Request, exc: fu_exceptions.InvalidPasswordException
    ) -> JSONResponse:
        return _json(
            status.HTTP_400_BAD_REQUEST,
            {"code": "INVALID_PASSWORD", "reason": str(exc.reason)},
        )

    @app.exception_handler(fu_exceptions.UserNotExists)
    async def _user_missing(
        _: Request, __: fu_exceptions.UserNotExists
    ) -> JSONResponse:
        return _json(status.HTTP_404_NOT_FOUND, "USER_NOT_FOUND")

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Se elimina `input`/`ctx`: de lo contrario FastAPI devuelve el valor enviado
        # (p. ej. contraseñas) y podría acabar en logs de proxies o clientes.
        errors = [
            {"loc": list(err["loc"]), "msg": err["msg"], "type": err["type"]}
            for err in exc.errors()
        ]
        return _json(status.HTTP_422_UNPROCESSABLE_CONTENT, errors)

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Solo tipo de excepción y ruta; sin cuerpo, cabeceras ni datos personales.
        logger.error(
            "Unhandled error on %s %s: %s",
            request.method,
            request.url.path,
            type(exc).__name__,
        )
        return _json(status.HTTP_500_INTERNAL_SERVER_ERROR, "INTERNAL_SERVER_ERROR")
