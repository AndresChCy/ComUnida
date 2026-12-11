"""Endpoints para OTROS MICROSERVICIOS (no para usuarios finales).

Se autentican con un token de servicio (``POST /auth/service-token``) y un scope mínimo.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from app.auth.service_principal import require_service_scope
from app.core.service_auth import SCOPE_USERS_READ_STATUS, ServicePrincipal
from app.dependencies.services import get_user_service
from app.models.user import User
from app.schemas.service_auth import UserStatus
from app.services.user_service import UserService

router = APIRouter(prefix="/internal", tags=["internal: service-to-service"])


@router.get("/users/{user_id}", response_model=UserStatus)
async def user_status(
    user_id: uuid.UUID,
    _: ServicePrincipal = Depends(require_service_scope(SCOPE_USERS_READ_STATUS)),
    service: UserService = Depends(get_user_service),
) -> User:
    """¿Existe y está activo? 404 si no existe. Devuelve solo ``id`` e ``is_active``."""
    return await service.get(user_id)
