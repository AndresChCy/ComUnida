from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.auth.dependencies import current_active_user
from app.dependencies.permissions import require_admin
from app.dependencies.services import get_user_service
from app.models.user import User
from app.schemas.user import AdminUserUpdate, Page, UserRead, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserRead)
async def read_me(user: User = Depends(current_active_user)) -> User:
    return user


@router.patch("/me", response_model=UserRead)
async def update_me(
    data: UserUpdate,
    request: Request,
    user: User = Depends(current_active_user),
    service: UserService = Depends(get_user_service),
) -> User:
    return await service.update_profile(user, data, request)


@router.get("", response_model=Page[UserRead])
async def list_users(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    is_active: bool | None = None,
    q: str | None = Query(None, max_length=100, description="Busca en correo y nombre"),
    _: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> Page[UserRead]:
    users, total = await service.list(
        limit=limit, offset=offset, is_active=is_active, search=q
    )
    return Page[UserRead](
        items=[UserRead.model_validate(u) for u in users],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{user_id}", response_model=UserRead)
async def read_user(
    user_id: uuid.UUID,
    actor: User = Depends(current_active_user),
    service: UserService = Depends(get_user_service),
) -> User:
    """El propio usuario o un administrador."""
    return await service.get_for_actor(user_id, actor)


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID,
    data: AdminUserUpdate,
    request: Request,
    actor: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> User:
    return await service.admin_update(user_id, data, actor, request)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_user(
    user_id: uuid.UUID,
    request: Request,
    actor: User = Depends(require_admin),
    service: UserService = Depends(get_user_service),
) -> Response:
    """Baja lógica (``is_active = false``); no borra datos."""
    await service.deactivate(user_id, actor, request)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
