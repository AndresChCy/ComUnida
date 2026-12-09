from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Forma de todos los errores de negocio: {"detail": "<mensaje>"}.

    El texto de `detail` es informativo; los clientes no deben depender de él.
    """

    detail: str


_ERROR_DESCRIPTIONS = {
    403: "El usuario no tiene permiso para esta operación",
    404: "El recurso no existe",
    409: "La operación choca con el estado actual del recurso",
    502: "La pasarela de pago (Transbank) no respondió",
    501: "Funcionalidad pendiente (integración con Users o membresías de Communities)",
}


def error_responses(*status_codes: int) -> dict:
    """Declara en OpenAPI las respuestas de error de una ruta."""
    return {
        code: {"model": ErrorResponse, "description": _ERROR_DESCRIPTIONS[code]}
        for code in status_codes
    }
