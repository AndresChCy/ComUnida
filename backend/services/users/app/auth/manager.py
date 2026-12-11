"""UserManager de FastAPI Users + dependencias de acceso a datos."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator

from fastapi import Depends, Request
from fastapi_users import BaseUserManager, UUIDIDMixin, exceptions, schemas
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import RutAlreadyExists
from app.db.database import get_async_session
from app.models.user import User
from app.services.notifier import UserNotifier, get_notifier

logger = logging.getLogger(__name__)

MAX_PASSWORD_LENGTH = 128


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    def __init__(
        self,
        user_db: SQLAlchemyUserDatabase[User, uuid.UUID],
        notifier: UserNotifier,
        settings: Settings,
    ) -> None:
        super().__init__(user_db)
        self.notifier = notifier
        self._settings = settings
        self.reset_password_token_secret = settings.RESET_PASSWORD_TOKEN_SECRET
        self.reset_password_token_lifetime_seconds = (
            settings.RESET_PASSWORD_TOKEN_LIFETIME_SECONDS
        )
        self.verification_token_secret = settings.VERIFICATION_TOKEN_SECRET
        self.verification_token_lifetime_seconds = (
            settings.VERIFICATION_TOKEN_LIFETIME_SECONDS
        )

    # ------------------------------------------------------------------ helpers
    @property
    def _session(self) -> AsyncSession:
        return self.user_db.session  # type: ignore[attr-defined]

    async def get_by_rut(self, rut: str) -> User | None:
        result = await self._session.execute(select(User).where(User.rut == rut))
        return result.scalar_one_or_none()

    async def _ensure_rut_available(
        self, rut: str, *, exclude_id: uuid.UUID | None = None
    ) -> None:
        existing = await self.get_by_rut(rut)
        if existing is not None and existing.id != exclude_id:
            raise RutAlreadyExists()

    async def _translate_integrity_error(self, email: str | None) -> Exception:
        """Condición de carrera: dos peticiones pasaron la comprobación previa a la vez
        y la restricción UNIQUE de la base de datos ganó. Se traduce al error de dominio."""
        await self._session.rollback()
        if email is not None:
            try:
                await self.get_by_email(email)
                return exceptions.UserAlreadyExists()
            except exceptions.UserNotExists:
                pass
        return RutAlreadyExists()

    # ------------------------------------------------------------------ política
    async def validate_password(self, password: str, user: schemas.UC | User) -> None:
        minimum = self._settings.PASSWORD_MIN_LENGTH
        if len(password) < minimum:
            raise exceptions.InvalidPasswordException(
                reason=f"Password should be at least {minimum} characters"
            )
        if len(password) > MAX_PASSWORD_LENGTH:
            raise exceptions.InvalidPasswordException(
                reason=f"Password should be at most {MAX_PASSWORD_LENGTH} characters"
            )
        email = getattr(user, "email", "") or ""
        local_part = email.split("@", 1)[0].lower()
        if email and (
            email.lower() in password.lower()
            or (len(local_part) >= 4 and local_part in password.lower())
        ):
            raise exceptions.InvalidPasswordException(
                reason="Password should not contain e-mail"
            )

    # ------------------------------------------------------------------ operaciones
    async def create(
        self,
        user_create: schemas.UC,
        safe: bool = False,
        request: Request | None = None,
    ) -> User:
        await self._ensure_rut_available(user_create.rut)  # type: ignore[attr-defined]
        try:
            return await super().create(user_create, safe=safe, request=request)
        except IntegrityError:
            raise await self._translate_integrity_error(user_create.email) from None

    async def update(
        self,
        user_update: schemas.UU,
        user: User,
        safe: bool = False,
        request: Request | None = None,
    ) -> User:
        new_rut: str | None = getattr(user_update, "rut", None)
        new_email: str | None = getattr(user_update, "email", None)
        if new_rut and new_rut != user.rut:
            await self._ensure_rut_available(new_rut, exclude_id=user.id)
        try:
            return await super().update(user_update, user, safe=safe, request=request)
        except IntegrityError:
            raise await self._translate_integrity_error(new_email) from None

    # ------------------------------------------------------------------ hooks
    async def on_after_register(
        self, user: User, request: Request | None = None
    ) -> None:
        logger.info("user registered user_id=%s", user.id)
        if not user.is_verified:
            await self.request_verify(user, request)

    async def on_after_update(
        self, user: User, update_dict: dict, request: Request | None = None
    ) -> None:
        logger.info("user updated user_id=%s fields=%s", user.id, sorted(update_dict))
        # Cambiar el correo lo marca como no verificado (lo hace FastAPI Users): reenviar.
        if "email" in update_dict and not user.is_verified and user.is_active:
            await self.request_verify(user, request)

    async def on_after_login(
        self, user: User, request: Request | None = None, response=None
    ) -> None:
        logger.info("user login user_id=%s", user.id)

    async def on_after_request_verify(
        self, user: User, token: str, request: Request | None = None
    ) -> None:
        await self.notifier.send_verification(user, token)

    async def on_after_verify(self, user: User, request: Request | None = None) -> None:
        logger.info("user verified user_id=%s", user.id)

    async def on_after_forgot_password(
        self, user: User, token: str, request: Request | None = None
    ) -> None:
        await self.notifier.send_password_reset(user, token)

    async def on_after_reset_password(
        self, user: User, request: Request | None = None
    ) -> None:
        logger.info("password reset user_id=%s", user.id)


# ---------------------------------------------------------------------- dependencias
async def get_user_db(
    session: AsyncSession = Depends(get_async_session),
) -> AsyncIterator[SQLAlchemyUserDatabase[User, uuid.UUID]]:
    yield SQLAlchemyUserDatabase(session, User)


async def get_user_manager(
    user_db: SQLAlchemyUserDatabase[User, uuid.UUID] = Depends(get_user_db),
    notifier: UserNotifier = Depends(get_notifier),
) -> AsyncIterator[UserManager]:
    yield UserManager(user_db, notifier, get_settings())
