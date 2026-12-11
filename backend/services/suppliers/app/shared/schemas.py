from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Forma de todos los errores de negocio: {"detail": "<mensaje>"}.

    El texto de `detail` es informativo; los clientes no deben depender de él.
    """

    detail: str


_ERROR_DESCRIPTIONS = {
    401: "Falta el token, es inválido o expiró",
    403: "El token no tiene el permiso requerido",
    404: "El recurso no existe",
    409: "La operación choca con el estado actual del recurso",
    502: "Falló una integración externa (envío de correo)",
}


def error_responses(*status_codes: int) -> dict:
    """Declara en OpenAPI las respuestas de error de una ruta.

    401 y 403 se añaden siempre: todas las rutas de negocio exigen token.
    """
    codes = sorted({401, 403, *status_codes})

    return {
        code: {"model": ErrorResponse, "description": _ERROR_DESCRIPTIONS[code]}
        for code in codes
    }
