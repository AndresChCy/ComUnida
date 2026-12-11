"""Autenticación servicio-a-servicio (OAuth2 *client credentials*).

Los demás microservicios (Community Shopping, ...) necesitan llamar a Users Service
SIN actuar en nombre de un usuario (p. ej. "¿este UUID existe y está activo?"). Para eso
cada servicio tiene un *service client* con scopes mínimos; canjea ``client_id`` +
``client_secret`` por un JWT RS256 de vida corta con ``token_use = "service"``.

* Un token de servicio NO sirve como token de usuario (su ``sub`` no es un usuario) ni al
  revés (los endpoints de servicio exigen ``token_use == "service"``).
* Los scopes y el estado ``is_active`` del cliente se vuelven a comprobar en BD en cada
  llamada: deshabilitar un cliente o quitarle un scope surte efecto de inmediato.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings

TOKEN_USE_SERVICE = "service"

SCOPE_USERS_READ_STATUS = "users:read-status"  # ¿existe / está activo el usuario X?
SCOPE_ERASURE_READ_FEED = (
    "erasure:read-feed"  # feed de usuarios suprimidos (Ley 21.719)
)
KNOWN_SCOPES = frozenset({SCOPE_USERS_READ_STATUS, SCOPE_ERASURE_READ_FEED})

CLIENT_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,49}$")


@dataclass(frozen=True, slots=True)
class ServicePrincipal:
    client_id: uuid.UUID
    name: str
    scopes: frozenset[str]


def issue_service_token(
    settings: Settings, client_id: uuid.UUID, scopes: list[str]
) -> tuple[str, int]:
    """Devuelve ``(jwt, expires_in_segundos)``. Audiencia: solo Users Service."""
    now = datetime.now(UTC)
    lifetime = settings.SERVICE_TOKEN_LIFETIME_SECONDS
    payload = {
        "iss": settings.JWT_ISSUER,
        "sub": str(client_id),
        "aud": [settings.JWT_SERVICE_AUDIENCE],
        "iat": now,
        "exp": now + timedelta(seconds=lifetime),
        "jti": uuid.uuid4().hex,
        "scope": " ".join(sorted(scopes)),
        "token_use": TOKEN_USE_SERVICE,
    }
    headers = {"kid": settings.JWT_KEY_ID} if settings.JWT_KEY_ID else None
    token = jwt.encode(
        payload, settings.private_key_pem, algorithm="RS256", headers=headers
    )
    return token, lifetime
