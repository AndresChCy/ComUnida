"""Autenticación: la identidad sale del JWT emitido por Users, nunca del cuerpo de la petición.

* El JWT se valida LOCALMENTE (firma RS256 con la clave pública, `iss`, `aud`, `exp`...),
  sin llamar a Users en cada petición (`app/shared/security.py`, copia del validador de Users).
* Un token válido puede pertenecer a un usuario desactivado hace minutos (los JWT no se
  revocan). Por eso las operaciones que escriben vuelven a preguntar a Users si el usuario
  sigue activo (`UsersClient.is_active_user`).
* MODO DEMOSTRACIÓN (`DEMO_USERS=true`, solo desarrollo): no hay token; la identidad es la
  que declara el cliente en el cuerpo (el comportamiento anterior).
"""

from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.shared.config import get_settings
from app.shared.exceptions import BusinessRuleViolation, PermissionDeniedError
from app.shared.security import JWTValidator, TokenValidationError

bearer_scheme = HTTPBearer(auto_error=False, scheme_name="bearerAuth")


@dataclass(frozen=True)
class Principal:
    """Quien hace la petición. `user_id` es None solo en modo demostración."""

    user_id: UUID | None


@lru_cache
def _build_validator() -> JWTValidator:
    settings = get_settings()
    public_key = settings.public_key_pem()

    if public_key is None:
        raise RuntimeError("Falta JWT_PUBLIC_KEY / JWT_PUBLIC_KEY_PATH")

    return JWTValidator(
        public_key, issuer=settings.jwt_issuer, audience=settings.jwt_audience
    )


def get_token_validator() -> JWTValidator | None:
    """None en modo demostración (sin autenticación)."""
    if get_settings().demo_users:
        return None

    return _build_validator()


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    validator: JWTValidator | None = Depends(get_token_validator),
) -> Principal:
    if validator is None:
        return Principal(user_id=None)

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    try:
        claims = validator.validate(credentials.credentials)
    except TokenValidationError:
        raise _unauthorized() from None

    return Principal(user_id=claims.user_id)


def resolve_actor(principal: Principal, claimed: UUID | None, field: str) -> UUID:
    """Id del usuario que actúa. Con token, `claimed` (deprecado) solo puede coincidir."""
    if principal.user_id is not None:
        if claimed is not None and claimed != principal.user_id:
            raise PermissionDeniedError(
                f"{field} does not match the authenticated user"
            )

        return principal.user_id

    if claimed is None:  # modo demostración: no hay token del que sacarlo
        raise BusinessRuleViolation(f"{field} is required")

    return claimed


def ensure_self(principal: Principal, user_id: UUID) -> None:
    """Operaciones sobre los datos de UN usuario: solo ese usuario."""
    if principal.user_id is not None and principal.user_id != user_id:
        raise PermissionDeniedError("You can only access your own resources")
