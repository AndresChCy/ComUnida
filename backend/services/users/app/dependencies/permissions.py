"""Dependencias de autorización GLOBAL de Users Service.

Solo cubre identidad/plataforma. Los permisos de dominio (administrador de comunidad,
pedidos, pagos...) los resuelve cada microservicio con su propia lógica.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Depends

from app.auth.dependencies import (
    current_active_user,
    current_superuser,
    optional_active_user,
)
from app.auth.service_principal import get_service_principal_optional, unauthorized
from app.core.exceptions import ForbiddenError
from app.core.privacy import ERASURE_FEED_ROLE, PRIVACY_OFFICER_ROLE
from app.core.service_auth import SCOPE_ERASURE_READ_FEED, ServicePrincipal
from app.models.user import User

# Administrador = superusuario de FastAPI Users (401 sin token, 403 si no es admin).
require_admin = current_superuser


def require_roles(*names: str) -> Callable[..., Awaitable[User]]:
    """Exige al menos uno de los roles globales indicados (los administradores pasan)."""
    allowed = set(names)

    async def dependency(user: User = Depends(current_active_user)) -> User:
        if user.is_superuser or allowed.intersection(role.name for role in user.roles):
            return user
        raise ForbiddenError()

    return dependency


def _role_names(user: User) -> set[str]:
    return {role.name for role in user.roles}


async def require_privacy_officer(user: User = Depends(current_active_user)) -> User:
    """Solo quien tenga EXPLÍCITAMENTE el rol ``data-protection-officer``.

    A diferencia de ``require_roles``, ser superusuario NO basta: la supresión de datos de
    terceros es una función separada de la administración general (separación de funciones).
    """
    if PRIVACY_OFFICER_ROLE in _role_names(user):
        return user
    raise ForbiddenError()


async def require_erasure_feed_access(
    principal: ServicePrincipal | None = Depends(get_service_principal_optional),
    user: User | None = Depends(optional_active_user),
) -> None:
    """Feed de supresiones: oficial, usuario con rol ``erasure-feed-reader`` o, lo recomendado,
    un *service client* con el scope ``erasure:read-feed`` (credenciales de máquina)."""
    if principal is not None and SCOPE_ERASURE_READ_FEED in principal.scopes:
        return
    if user is not None:
        if _role_names(user) & {PRIVACY_OFFICER_ROLE, ERASURE_FEED_ROLE}:
            return
        raise ForbiddenError()
    if principal is not None:
        raise ForbiddenError()
    raise unauthorized()
