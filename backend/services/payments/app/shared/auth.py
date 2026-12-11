"""Autenticación: la identidad sale del JWT emitido por Users, nunca del cuerpo de la petición.

El JWT se valida LOCALMENTE (firma RS256 con la clave pública, `iss`, `aud`, `exp`...), sin
llamar a Users (`app/shared/security.py`, copia del validador de Users). Que la persona siga
activa y sea miembro de la comunidad lo comprueba community_shopping al preparar el pago.

`/api/v1/payments/return` NO usa esto: lo llama el navegador al volver de Transbank, sin token.
"""

from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.shared.config import get_settings
from app.shared.exceptions import PermissionDeniedError
from app.shared.security import JWTValidator, TokenValidationError

bearer_scheme = HTTPBearer(auto_error=False, scheme_name="bearerAuth")


@dataclass(frozen=True)
class Principal:
    """Quien hace la petición."""

    user_id: UUID


@lru_cache
def get_token_validator() -> JWTValidator:
    settings = get_settings()
    public_key = settings.public_key_pem()

    if public_key is None:
        raise RuntimeError("Falta JWT_PUBLIC_KEY / JWT_PUBLIC_KEY_PATH")

    return JWTValidator(public_key, issuer=settings.jwt_issuer, audience=settings.jwt_audience)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    validator: JWTValidator = Depends(get_token_validator),
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    try:
        claims = validator.validate(credentials.credentials)
    except TokenValidationError:
        raise _unauthorized() from None

    return Principal(user_id=claims.user_id)


def resolve_actor(principal: Principal, claimed: UUID | None, field: str) -> UUID:
    """Id de quien paga. `claimed` (deprecado) solo puede coincidir con el del token."""
    if claimed is not None and claimed != principal.user_id:
        raise PermissionDeniedError(f"{field} does not match the authenticated user")

    return principal.user_id
