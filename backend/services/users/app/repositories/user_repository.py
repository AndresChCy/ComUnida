from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class UserRepository:
    """Consultas de lectura sobre usuarios. Las escrituras de identidad pasan por el
    UserManager (hash de contraseñas, hooks, reglas de FastAPI Users)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def count_active_superusers(
        self, *, exclude_id: uuid.UUID | None = None
    ) -> int:
        statement = (
            select(func.count())
            .select_from(User)
            .where(
                User.is_superuser == True,
                User.is_active == True,  # noqa: E712
            )
        )
        if exclude_id is not None:
            statement = statement.where(User.id != exclude_id)
        return int(await self._session.scalar(statement) or 0)

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        is_active: bool | None = None,
        search: str | None = None,
    ) -> tuple[Sequence[User], int]:
        filters = []
        if is_active is not None:
            filters.append(User.is_active == is_active)
        if search:
            pattern = f"%{_escape_like(search.strip().lower())}%"
            filters.append(
                or_(
                    func.lower(User.email).like(pattern, escape="\\"),
                    func.lower(User.first_name).like(pattern, escape="\\"),
                    func.lower(User.last_name).like(pattern, escape="\\"),
                )
            )
        total = await self._session.scalar(
            select(func.count()).select_from(User).where(*filters)
        )
        statement = (
            select(User)
            .where(*filters)
            .order_by(User.created_at, User.id)  # type: ignore[arg-type]
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(statement)
        return result.scalars().all(), int(total or 0)
