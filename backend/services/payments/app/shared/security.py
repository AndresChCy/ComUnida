"""Validación local y reutilizable de JWT RS256 emitidos por Users Service.

ESTE ARCHIVO ES AUTOCONTENIDO (solo depende de PyJWT y, opcionalmente, FastAPI) para que
pueda copiarse tal cual a Community Service, Orders Service, etc.

Un servicio consumidor únicamente necesita:
  * la CLAVE PÚBLICA de Users Service (no es un secreto),
  * el emisor esperado (``iss``),
  * su propia audiencia (``aud``).

La validación es 100 % local: no consulta a Users Service en cada petición.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ALLOWED_ALGORITHM = "RS256"
REQUIRED_CLAIMS = ("sub", "iss", "aud", "iat", "exp")


class TokenValidationError(Exception):
    """Token inválido (firma, algoritmo, expiración, emisor, audiencia, claims)."""


@dataclass(frozen=True, slots=True)
class TokenClaims:
    """Claims verificados de un access token."""

    user_id: uuid.UUID
    issuer: str
    audiences: tuple[str, ...]
    issued_at: datetime
    expires_at: datetime
    token_id: str | None
    raw: dict[str, Any]


class JWTValidator:
    """Valida access tokens RS256 usando exclusivamente la clave pública."""

    def __init__(
        self,
        public_key: str,
        *,
        issuer: str,
        audience: str,
        leeway_seconds: int = 0,
    ) -> None:
        if not public_key or "PRIVATE KEY" in public_key:
            # Defensa: un consumidor jamás debe tener (ni cargar) la clave privada.
            raise ValueError("Se requiere una clave PÚBLICA RSA en formato PEM")
        self._public_key = public_key
        self._issuer = issuer
        self._audience = audience
        self._leeway = leeway_seconds

    def validate(self, token: str) -> TokenClaims:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise TokenValidationError("Token malformado") from exc

        # Se comprueba el algoritmo ANTES de verificar (evita `none` y confusión RS256/HS256).
        if header.get("alg") != ALLOWED_ALGORITHM:
            raise TokenValidationError("Algoritmo no permitido")

        try:
            payload: dict[str, Any] = jwt.decode(
                token,
                self._public_key,
                algorithms=[ALLOWED_ALGORITHM],
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": list(REQUIRED_CLAIMS)},
            )
        except jwt.PyJWTError as exc:
            # No se propaga el detalle al cliente: puede ayudar a un atacante.
            raise TokenValidationError(type(exc).__name__) from exc

        try:
            user_id = uuid.UUID(str(payload["sub"]))
        except (ValueError, TypeError, AttributeError) as exc:
            raise TokenValidationError("`sub` no es un UUID válido") from exc

        aud = payload["aud"]
        audiences = (aud,) if isinstance(aud, str) else tuple(aud)
        return TokenClaims(
            user_id=user_id,
            issuer=payload["iss"],
            audiences=audiences,
            issued_at=datetime.fromtimestamp(payload["iat"], tz=UTC),
            expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
            token_id=payload.get("jti"),
            raw=payload,
        )


def build_bearer_dependency(
    validator: JWTValidator,
) -> Callable[..., Awaitable[TokenClaims]]:
    """Crea una dependencia de FastAPI: ``Authorization: Bearer`` -> ``TokenClaims``.

    Responde 401 (con ``WWW-Authenticate: Bearer``) ante token ausente, inválido o expirado.
    Uso::

        validator = JWTValidator(PUBLIC_KEY, issuer="users-service", audience="community-service")
        current_claims = build_bearer_dependency(validator)

        @router.get("/communities")
        async def list_communities(claims: TokenClaims = Depends(current_claims)): ...
    """
    scheme = HTTPBearer(auto_error=False, scheme_name="UsersServiceJWT")

    async def current_claims(
        credentials: HTTPAuthorizationCredentials | None = Depends(scheme),
    ) -> TokenClaims:
        unauthorized = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise unauthorized
        try:
            return validator.validate(credentials.credentials)
        except TokenValidationError as exc:
            raise unauthorized from exc

    return current_claims
