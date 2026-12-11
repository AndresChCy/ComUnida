"""Composición de servicios/repositorios por petición (misma AsyncSession en toda la petición)."""

from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.manager import UserManager, get_user_manager
from app.db.database import get_async_session
from app.repositories.erasure_repository import ErasureRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.services.erasure_service import ErasureService
from app.services.notifier import UserNotifier, get_notifier
from app.services.role_service import RoleService
from app.services.user_service import UserService


def get_user_service(
    manager: UserManager = Depends(get_user_manager),
    session: AsyncSession = Depends(get_async_session),
) -> UserService:
    return UserService(manager, UserRepository(session))


def get_role_service(session: AsyncSession = Depends(get_async_session)) -> RoleService:
    return RoleService(RoleRepository(session), UserRepository(session))


def get_erasure_service(
    request: Request,
    manager: UserManager = Depends(get_user_manager),
    session: AsyncSession = Depends(get_async_session),
    notifier: UserNotifier = Depends(get_notifier),
) -> ErasureService:
    return ErasureService(
        session,
        UserRepository(session),
        ErasureRepository(session),
        manager,
        notifier,
        request.app.state.settings,
    )
