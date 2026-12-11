from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence

from fastapi import Request

from app.auth.manager import UserManager
from app.core.exceptions import CannotRevokeOwnAccess, ForbiddenError, UserNotFound
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import AdminUserUpdate, UserUpdate

logger = logging.getLogger(__name__)


class UserService:
    def __init__(self, manager: UserManager, repository: UserRepository) -> None:
        self._manager = manager
        self._repo = repository

    async def get(self, user_id: uuid.UUID) -> User:
        user = await self._repo.get(user_id)
        if user is None:
            raise UserNotFound()
        return user

    async def get_for_actor(self, user_id: uuid.UUID, actor: User) -> User:
        """El propio usuario o un administrador. Cualquier otro caso: 403."""
        if actor.id != user_id and not actor.is_superuser:
            raise ForbiddenError()
        return await self.get(user_id)

    async def list(
        self, *, limit: int, offset: int, is_active: bool | None, search: str | None
    ) -> tuple[Sequence[User], int]:
        return await self._repo.list(
            limit=limit, offset=offset, is_active=is_active, search=search
        )

    async def update_profile(
        self, user: User, data: UserUpdate, request: Request | None = None
    ) -> User:
        # safe=True: FastAPI Users descarta is_superuser/is_active/is_verified (defensa en
        # profundidad: el esquema ``UserUpdate`` ya los rechaza con 422).
        return await self._manager.update(data, user, safe=True, request=request)

    async def admin_update(
        self,
        user_id: uuid.UUID,
        data: AdminUserUpdate,
        actor: User,
        request: Request | None = None,
    ) -> User:
        target = await self.get(user_id)
        if target.id == actor.id and (
            data.is_active is False or data.is_superuser is False
        ):
            raise CannotRevokeOwnAccess()
        return await self._manager.update(data, target, safe=False, request=request)

    async def deactivate(
        self, user_id: uuid.UUID, actor: User, request: Request | None = None
    ) -> User:
        """Baja lógica: el usuario no podrá autenticarse ni usar endpoints protegidos."""
        target = await self.get(user_id)
        if target.id == actor.id:
            raise CannotRevokeOwnAccess()
        if not target.is_active:
            return target
        updated = await self._manager.update(
            AdminUserUpdate(is_active=False), target, safe=False, request=request
        )
        logger.info("user deactivated user_id=%s by=%s", updated.id, actor.id)
        return updated
