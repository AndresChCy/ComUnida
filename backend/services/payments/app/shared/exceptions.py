"""Errores de dominio.

Los servicios lanzan estas excepciones sin conocer FastAPI; la capa HTTP
(`app/main.py`) las traduce a códigos de estado.
"""


class DomainError(Exception):
    """Base de todos los errores de negocio."""

    def __init__(self, message: str = "") -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    """El recurso solicitado no existe."""


class ConflictError(DomainError):
    """La operación choca con el estado actual (duplicados, pedido cerrado...)."""


class PermissionDeniedError(DomainError):
    """El usuario no está autorizado para realizar la operación."""


class BusinessRuleViolation(DomainError):
    """Los datos son válidos en formato pero incumplen una regla de negocio."""


class PendingFeatureError(DomainError):
    """Funcionalidad prevista pero todavía no implementada (501 en community_shopping)."""


class PaymentGatewayError(DomainError):
    """La pasarela de pago (Transbank) no respondió o rechazó la solicitud."""


class OrdersServiceUnavailableError(DomainError):
    """community_shopping no respondió o respondió con un error inesperado."""
