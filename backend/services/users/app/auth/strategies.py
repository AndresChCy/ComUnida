"""Estrategia JWT RS256 de Users Service.

FastAPI Users (``JWTStrategy``) escribe únicamente ``sub``, ``aud`` y ``exp`` y no
valida el emisor, así que se extiende para:

* firmar con la CLAVE PRIVADA (RS256) y emitir ``iss``, ``sub``, ``aud``, ``iat``,
  ``exp`` y ``jti`` (identificador único, base de una futura lista de revocación);
* validar al leer con el MISMO ``JWTValidator`` que usarán los demás microservicios
  (así Users Service verifica sus tokens exactamente igual que cualquier consumidor);
* no incluir RUT, correo ni ningún dato personal en el token.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi_users import exceptions
from fastapi_users.authentication.strategy.jwt import JWTStrategy

from app.core.security import JWTValidator, TokenValidationError
from app.models.user import User


class RS256JWTStrategy(JWTStrategy[User, uuid.UUID]):
    def __init__(
        self,
        *,
        private_key: str,
        public_key: str,
        lifetime_seconds: int,
        issuer: str,
        audiences: list[str],
        service_audience: str,
        key_id: str | None = None,
    ) -> None:
        # `token_audience` en FastAPI Users = audiencias con las que se emite el token.
        super().__init__(
            secret=private_key,
            lifetime_seconds=lifetime_seconds,
            token_audience=list(audiences),
            algorithm="RS256",
            public_key=public_key,
        )
        self._issuer = issuer
        self._key_id = key_id
        # Users Service exige SU audiencia en sus propios endpoints.
        self._validator = JWTValidator(
            public_key, issuer=issuer, audience=service_audience
        )

    async def write_token(self, user: User) -> str:
        now = datetime.now(UTC)
        payload = {
            "iss": self._issuer,
            "sub": str(user.id),
            "aud": list(self.token_audience),
            "iat": now,
            "exp": now + timedelta(seconds=self.lifetime_seconds or 0),
            "jti": uuid.uuid4().hex,
        }
        headers = {"kid": self._key_id} if self._key_id else None
        return jwt.encode(payload, self.encode_key, algorithm="RS256", headers=headers)  # type: ignore[arg-type]

    async def read_token(self, token, user_manager):  # type: ignore[no-untyped-def]
        if token is None:
            return None
        try:
            claims = self._validator.validate(token)
        except TokenValidationError:
            return None
        try:
            return await user_manager.get(claims.user_id)
        except (exceptions.UserNotExists, exceptions.InvalidID):
            return None
