from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Forma de todos los errores de negocio: {"detail": "<mensaje>"}."""

    detail: str


_ERROR_DESCRIPTIONS = {
    401: "Falta el token o no es válido",
    403: "El usuario no tiene permiso para esta operación",
    404: "El recurso no existe",
    409: "La operación choca con el estado actual del recurso",
    422: "La operación incumple una regla de negocio",
    501: "Funcionalidad pendiente en el servicio de pedidos (p. ej. integración con Users)",
    502: "La pasarela de pago (Transbank) no respondió",
    503: "El servicio de pedidos (community_shopping) no está disponible",
}


def error_responses(*status_codes: int) -> dict:
    """Declara en OpenAPI las respuestas de error de una ruta."""
    return {
        code: {"model": ErrorResponse, "description": _ERROR_DESCRIPTIONS[code]}
        for code in status_codes
    }
