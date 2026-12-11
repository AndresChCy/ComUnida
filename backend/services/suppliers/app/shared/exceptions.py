"""Errores de dominio.

Los servicios lanzan estas excepciones sin conocer FastAPI ni gRPC; cada
interfaz las traduce en su borde:

* REST  -> `app/main.py`                  (códigos HTTP)
* gRPC  -> `app/grpc_server/errors.py`    (códigos de estado gRPC)

| Error                  | HTTP | gRPC                |
|------------------------|------|---------------------|
| AuthenticationError    | 401  | UNAUTHENTICATED     |
| PermissionDeniedError  | 403  | PERMISSION_DENIED   |
| NotFoundError          | 404  | NOT_FOUND           |
| ConflictError          | 409  | FAILED_PRECONDITION |
| BusinessRuleViolation  | 422  | INVALID_ARGUMENT    |
| ExternalServiceError   | 502  | UNAVAILABLE         |
"""


class DomainError(Exception):
    """Base de todos los errores de negocio."""

    def __init__(self, message: str = "") -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    """El recurso solicitado no existe."""


class ConflictError(DomainError):
    """La operación choca con el estado actual (proveedor inactivo, transición inválida...)."""


class PermissionDeniedError(DomainError):
    """El llamador está autenticado pero no tiene permiso para la operación."""


class AuthenticationError(DomainError):
    """Falta el token, es inválido o expiró."""


class BusinessRuleViolation(DomainError):
    """Los datos son válidos en formato pero incumplen una regla de negocio."""


class ExternalServiceError(DomainError):
    """Falló una integración externa (por ejemplo, el envío de correo)."""
