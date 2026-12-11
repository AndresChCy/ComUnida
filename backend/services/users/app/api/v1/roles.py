from __future__ import annotations

import uuid
from collections.abc import Sequence

from fastapi import APIRouter, Depends, Response, status

from app.dependencies.permissions import require_admin
from app.dependencies.services import get_role_service
from app.models.role import Role
from app.schemas.role import RoleCreate, RoleRead, RoleUpdate
from app.services.role_service import RoleService

router = APIRouter(
    prefix="/roles", tags=["roles"], dependencies=[Depends(require_admin)]
)


@router.get("", response_model=list[RoleRead])
async def list_roles(
    service: RoleService = Depends(get_role_service),
) -> Sequence[Role]:
    return await service.list()


@router.post("", response_model=RoleRead, status_code=status.HTTP_201_CREATED)
async def create_role(
    data: RoleCreate, service: RoleService = Depends(get_role_service)
) -> Role:
    return await service.create(data)


@router.patch("/{role_id}", response_model=RoleRead)
async def update_role(
    role_id: uuid.UUID,
    data: RoleUpdate,
    service: RoleService = Depends(get_role_service),
) -> Role:
    return await service.update(role_id, data)


@router.post("/{role_id}/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def assign_role(
    role_id: uuid.UUID,
    user_id: uuid.UUID,
    service: RoleService = Depends(get_role_service),
) -> Response:
    await service.assign(role_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{role_id}/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_role(
    role_id: uuid.UUID,
    user_id: uuid.UUID,
    service: RoleService = Depends(get_role_service),
) -> Response:
    await service.remove(role_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
