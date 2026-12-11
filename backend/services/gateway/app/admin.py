"""Acceso de administración a Suppliers.

Suppliers NO conoce a las personas: solo valida un JWT propio con scopes. Y el JWT de Users no
trae roles (admin = `is_superuser` en la BD de Users). Por eso el gateway hace de traductor:

1. Comprueba con Users (con el token del propio usuario) que sea superusuario activo.
2. Acuña un token de corta duración para Suppliers con los scopes de administración.

El resultado positivo se recuerda `ADMIN_CACHE_TTL_SECONDS` (por defecto 30 s): ese es el
máximo que un administrador degradado conserva el acceso. Nunca se cachea un "no".
"""

import time
from uuid import UUID

import httpx2
import jwt

from app.config import Settings

ADMIN_SCOPES = "catalog:read catalog:write purchases:read purchases:write purchases:send"
_MAX_CACHE_ENTRIES = 2048


class UsersUnavailable(Exception):
    """Users no pudo responder: no equivale a «no es administrador»."""


class AdminChecker:
    def __init__(self, client: httpx2.AsyncClient, settings: Settings, clock=time.monotonic) -> None:
        self._client = client
        self._users_url = (settings.users_url or "").rstrip("/")
        self._ttl = settings.admin_cache_ttl_seconds
        self._clock = clock
        self._admins: dict[UUID, float] = {}

    async def is_admin(self, user_id: UUID, bearer_token: str) -> bool:
        now = self._clock()
        expires = self._admins.get(user_id)

        if expires is not None and now < expires:
            return True

        try:
            response = await self._client.get(
                f"{self._users_url}/api/v1/users/me",
                headers={"Authorization": f"Bearer {bearer_token}"},
            )
        except httpx2.HTTPError as exc:
            raise UsersUnavailable from exc

        if response.status_code in (401, 403):
            self._admins.pop(user_id, None)
            return False

        if response.status_code != 200:
            raise UsersUnavailable

        try:
            body = response.json()
        except ValueError as exc:
            raise UsersUnavailable from exc

        admin = (
            isinstance(body, dict)
            and body.get("id") == str(user_id)          # el token y el perfil deben ser del mismo usuario
            and body.get("is_superuser") is True
            and body.get("is_active") is True
        )

        if not admin:
            self._admins.pop(user_id, None)
            return False

        if len(self._admins) >= _MAX_CACHE_ENTRIES:
            self._admins = {k: v for k, v in self._admins.items() if v > now}

        if self._ttl > 0:
            self._admins[user_id] = now + self._ttl

        return True


class SuppliersTokenMinter:
    """Token de servicio para Suppliers en nombre de un administrador."""

    def __init__(self, settings: Settings) -> None:
        self._key = settings.suppliers_key()
        self._algorithm = settings.suppliers_jwt_algorithm
        self._issuer = settings.suppliers_jwt_issuer
        self._audience = settings.suppliers_jwt_audience
        self._ttl = settings.suppliers_token_ttl_seconds

    @property
    def configured(self) -> bool:
        return bool(self._key)

    def mint(self, user_id: UUID) -> str:
        now = int(time.time())
        claims = {
            "sub": str(user_id),                 # auditoría: quién administra
            "aud": self._audience,
            "scope": ADMIN_SCOPES,
            "iat": now,
            "exp": now + self._ttl,
        }

        if self._issuer:
            claims["iss"] = self._issuer

        return jwt.encode(claims, self._key, algorithm=self._algorithm)
