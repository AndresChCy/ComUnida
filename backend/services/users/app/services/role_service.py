from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import RoleAlreadyExists, RoleNotFound, UserNotFound
from app.models.role import Role
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.schemas.role import RoleCreate, RoleUpdate


class RoleService:
    """Roles GLOBALES de plataforma. No contiene permisos de dominio."""

    def __init__(self, roles: RoleRepository, users: UserRepository) -> None:
        self._roles = roles
        self._users = users

    async def list(self) -> Sequence[Role]:
        return await self._roles.list()

    async def _get(self, role_id: uuid.UUID) -> Role:
        role = await self._roles.get(role_id)
        if role is None:
            raise RoleNotFound()
        return role

    async def create(self, data: RoleCreate) -> Role:
        if await self._roles.get_by_name(data.name) is not None:
            raise RoleAlreadyExists()
        role = Role(name=data.name, description=data.description)
        self._roles.add(role)
        try:
            await self._roles.commit()
        except IntegrityError:
            await self._roles.rollback()
            raise RoleAlreadyExists() from None
        await self._roles.refresh(role)
        return role

    async def update(self, role_id: uuid.UUID, data: RoleUpdate) -> Role:
        role = await self._get(role_id)
        changes = data.model_dump(exclude_unset=True)
        if "name" in changes:
            if changes["name"] is None:
                changes.pop("name")
            else:
                other = await self._roles.get_by_name(changes["name"])
                if other is not None and other.id != role.id:
                    raise RoleAlreadyExists()
        for field, value in changes.items():
            setattr(role, field, value)
        try:
            await self._roles.commit()
        except IntegrityError:
            await self._roles.rollback()
            raise RoleAlreadyExists() from None
        await self._roles.refresh(role)
        return role

    async def assign(self, role_id: uuid.UUID, user_id: uuid.UUID) -> None:
        role = await self._get(role_id)
        user = await self._users.get(user_id)
        if user is None:
            raise UserNotFound()
        if role not in user.roles:  # idempotente
            user.roles.append(role)
            await self._roles.commit()

    async def remove(self, role_id: uuid.UUID, user_id: uuid.UUID) -> None:
        role = await self._get(role_id)
        user = await self._users.get(user_id)
        if user is None:
            raise UserNotFound()
        if role in user.roles:  # idempotente
            user.roles.remove(role)
            await self._roles.commit()
