"""Dependencias FastAPI para endpoints que solo otros microservicios (con scope) pueden llamar."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.core.security import JWTValidator, TokenValidationError
from app.core.service_auth import TOKEN_USE_SERVICE, ServicePrincipal
from app.db.database import get_async_session
from app.models.service_client import ServiceClient

_bearer = HTTPBearer(auto_error=False, scheme_name="ServiceToken")


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="UNAUTHORIZED",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_service_principal_optional(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_async_session),
) -> ServicePrincipal | None:
    """``None`` si no hay token de SERVICIO válido (un token de usuario también da ``None``)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    settings = request.app.state.settings
    validator = JWTValidator(
        settings.public_key_pem,
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_SERVICE_AUDIENCE,
    )
    try:
        claims = validator.validate(credentials.credentials)
    except TokenValidationError:
        return None
    if claims.raw.get("token_use") != TOKEN_USE_SERVICE:
        return None

    client = await session.get(ServiceClient, claims.user_id)
    if client is None or not client.is_active:
        return None
    # Vigente = lo que dice el token ∩ lo que el cliente tiene concedido AHORA.
    granted = frozenset(str(claims.raw.get("scope", "")).split()) & client.scope_set
    return ServicePrincipal(client_id=client.id, name=client.name, scopes=granted)


def require_service_scope(scope: str) -> Callable[..., Awaitable[ServicePrincipal]]:
    async def dependency(
        principal: ServicePrincipal | None = Depends(get_service_principal_optional),
    ) -> ServicePrincipal:
        if principal is None:
            raise unauthorized()
        if scope not in principal.scopes:
            raise ForbiddenError()
        return principal

    return dependency
