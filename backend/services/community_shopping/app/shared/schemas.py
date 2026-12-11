from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, PlainSerializer

# Importes y cantidades de salida: SIEMPRE texto con decimales fijos, nunca número
# (mismo criterio que `AmountOut` de Orders). Los usan Catalog y las solicitudes de compra.
PriceOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.2f}", return_type=str, when_used="json")]
ContentOut = Annotated[Decimal, PlainSerializer(lambda value: f"{value:.3f}", return_type=str, when_used="json")]


class ErrorResponse(BaseModel):
    """Forma de todos los errores de negocio: {"detail": "<mensaje>"}.

    El texto de `detail` es informativo; los clientes no deben depender de él.
    """

    detail: str


_ERROR_DESCRIPTIONS = {
    401: "Falta el token, es inválido o expiró",
    403: "El usuario no tiene permiso para esta operación",
    404: "El recurso no existe",
    409: "La operación choca con el estado actual del recurso",
    501: "Funcionalidad pendiente (integración con Suppliers sin configurar)",
    503: "Un microservicio del que depende la operación (Users o Suppliers) no está disponible; reintentar más tarde",
}


def error_responses(*status_codes: int) -> dict:
    """Declara en OpenAPI las respuestas de error de una ruta."""
    return {
        code: {"model": ErrorResponse, "description": _ERROR_DESCRIPTIONS[code]}
        for code in status_codes
    }
