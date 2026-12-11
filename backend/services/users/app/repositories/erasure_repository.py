from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.privacy import ErasureStatus
from app.models.erasure import DataErasureRequest


class ErasureRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, request: DataErasureRequest) -> None:
        self._session.add(request)

    async def get(
        self, request_id: uuid.UUID, *, for_update: bool = False
    ) -> DataErasureRequest | None:
        statement = select(DataErasureRequest).where(
            DataErasureRequest.id == request_id
        )
        if for_update:
            statement = (
                statement.with_for_update()
            )  # serializa decisiones concurrentes (PostgreSQL)
        return (await self._session.execute(statement)).scalar_one_or_none()

    async def get_open_for_subject(
        self, user_id: uuid.UUID
    ) -> DataErasureRequest | None:
        result = await self._session.execute(
            select(DataErasureRequest).where(
                DataErasureRequest.subject_user_id == user_id,
                DataErasureRequest.status == ErasureStatus.PENDING,
            )
        )
        return result.scalar_one_or_none()

    async def list_for_subject(
        self, user_id: uuid.UUID
    ) -> Sequence[DataErasureRequest]:
        result = await self._session.execute(
            select(DataErasureRequest)
            .where(DataErasureRequest.subject_user_id == user_id)
            .order_by(DataErasureRequest.created_at.desc())
        )
        return result.scalars().all()

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        status: str | None,
        overdue_before: datetime | None,
    ) -> tuple[Sequence[DataErasureRequest], int]:
        filters = []
        if status:
            filters.append(DataErasureRequest.status == status)
        if overdue_before is not None:
            filters.append(DataErasureRequest.status == ErasureStatus.PENDING)
            filters.append(DataErasureRequest.due_at < overdue_before)
        total = await self._session.scalar(
            select(func.count()).select_from(DataErasureRequest).where(*filters)
        )
        result = await self._session.execute(
            select(DataErasureRequest)
            .where(*filters)
            .order_by(DataErasureRequest.due_at, DataErasureRequest.id)
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all(), int(total or 0)

    async def completed_since(
        self, since: datetime | None, limit: int
    ) -> Sequence[DataErasureRequest]:
        statement = select(DataErasureRequest).where(
            DataErasureRequest.status == ErasureStatus.COMPLETED
        )
        if since is not None:
            statement = statement.where(DataErasureRequest.resolved_at >= since)
        result = await self._session.execute(
            statement.order_by(
                DataErasureRequest.resolved_at, DataErasureRequest.id
            ).limit(limit)
        )
        return result.scalars().all()
