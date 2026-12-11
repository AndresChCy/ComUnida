from __future__ import annotations

import secrets

from fastapi_users.password import PasswordHelper
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DomainError
from app.core.service_auth import CLIENT_NAME_RE, KNOWN_SCOPES
from app.models.service_client import ServiceClient

_helper = PasswordHelper()
# Hash de relleno: autenticar un cliente inexistente cuesta lo mismo que uno real (sin filtrar
# por tiempo qué nombres existen).
_DUMMY_HASH = _helper.hash("dummy-secret-for-timing")


class InvalidClient(DomainError):
    status_code = 401
    code = "INVALID_CLIENT"


class InvalidScope(DomainError):
    status_code = 400
    code = "INVALID_SCOPE"


class ServiceClientError(ValueError):
    """Error de administración (CLI)."""


def _validate_scopes(scopes: list[str]) -> list[str]:
    unknown = set(scopes) - KNOWN_SCOPES
    if unknown or not scopes:
        raise ServiceClientError(
            f"Scopes inválidos {sorted(unknown)}; válidos: {sorted(KNOWN_SCOPES)}"
        )
    return sorted(set(scopes))


async def _get_by_name(session: AsyncSession, name: str) -> ServiceClient | None:
    result = await session.execute(
        select(ServiceClient).where(ServiceClient.name == name.lower())
    )
    return result.scalar_one_or_none()


async def create_client(
    session: AsyncSession, name: str, scopes: list[str]
) -> tuple[ServiceClient, str]:
    """Crea el cliente y devuelve ``(cliente, secreto_en_claro)``. El secreto NO se puede recuperar."""
    if not CLIENT_NAME_RE.match(name):
        raise ServiceClientError(
            "name: minúsculas, dígitos y guiones (2-50), empieza con letra"
        )
    secret = secrets.token_urlsafe(48)
    client = ServiceClient(
        name=name,
        secret_hash=_helper.hash(secret),
        scopes=" ".join(_validate_scopes(scopes)),
    )
    session.add(client)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ServiceClientError(f"Ya existe un cliente '{name}'") from None
    return client, secret


async def rotate_secret(session: AsyncSession, name: str) -> tuple[ServiceClient, str]:
    client = await _get_by_name(session, name)
    if client is None:
        raise ServiceClientError(f"No existe el cliente '{name}'")
    secret = secrets.token_urlsafe(48)
    client.secret_hash = _helper.hash(secret)
    await session.commit()
    return client, secret


async def set_active(session: AsyncSession, name: str, active: bool) -> ServiceClient:
    client = await _get_by_name(session, name)
    if client is None:
        raise ServiceClientError(f"No existe el cliente '{name}'")
    client.is_active = active
    await session.commit()
    return client


async def authenticate(
    session: AsyncSession, name: str, secret: str, requested_scope: str | None
) -> tuple[ServiceClient, list[str]]:
    """Valida credenciales y devuelve los scopes a emitir (subconjunto de los concedidos)."""
    client = await _get_by_name(session, name)
    stored = client.secret_hash if client is not None else _DUMMY_HASH
    verified, _ = _helper.verify_and_update(secret, stored)
    if client is None or not verified or not client.is_active:
        raise InvalidClient()
    granted = client.scope_set
    if requested_scope:
        wanted = set(requested_scope.split())
        if not wanted <= granted:
            raise InvalidScope()
        return client, sorted(wanted)
    return client, sorted(granted)
