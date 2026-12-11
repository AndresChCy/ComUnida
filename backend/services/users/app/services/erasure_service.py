"""Supresión de datos personales (Ley 21.719, art. 7 y 11).

Principios de diseño:
* Una solicitud NO borra nada por sí sola: la decide y ejecuta una persona con el rol
  ``data-protection-officer`` tras revisar las excepciones del art. 7.
* La ejecución es irreversible, por eso exige: re-autenticación con contraseña, confirmación
  del UUID y una revisión documentada.
* El libro de solicitudes (``data_erasure_requests``) sobrevive al borrado y NO contiene datos
  personales: permite demostrar plazos y decisiones (principio de responsabilidad).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.manager import UserManager
from app.core.config import Settings
from app.core.exceptions import (
    CannotEraseLastAdmin,
    CannotProcessOwnRequest,
    ErasureConfirmationMismatch,
    ErasureExtensionNotAllowed,
    ErasureRequestAlreadyOpen,
    ErasureRequestNotFound,
    ErasureRequestNotPending,
    FourEyesRequired,
    ReauthenticationFailed,
    UserNotFound,
)
from app.core.privacy import (
    AGENCY_COMPLAINT_NOTICE,
    ErasureChannel,
    ErasureStatus,
)
from app.models.erasure import DataErasureRequest
from app.models.user import User
from app.repositories.erasure_repository import ErasureRepository
from app.repositories.user_repository import UserRepository
from app.schemas.privacy import (
    ExecuteErasure,
    ExtendRequest,
    OfficerErasureRequestCreate,
    RejectRequest,
    SelfErasureRequestCreate,
)
from app.services.notifier import PrivacyNoticeKind, UserNotifier

logger = logging.getLogger(__name__)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class ErasureService:
    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        requests: ErasureRepository,
        manager: UserManager,
        notifier: UserNotifier,
        settings: Settings,
    ) -> None:
        self._session = session
        self._users = users
        self._requests = requests
        self._manager = manager
        self._notifier = notifier
        self._settings = settings

    # ------------------------------------------------------------------ helpers
    def _verify_password(self, actor: User, password: str) -> None:
        """Re-autenticación: un token robado no basta para acciones destructivas."""
        verified, _ = self._manager.password_helper.verify_and_update(
            password, actor.hashed_password
        )
        if not verified:
            raise ReauthenticationFailed()

    async def _get_request(
        self, request_id: uuid.UUID, *, for_update: bool = False
    ) -> DataErasureRequest:
        request = await self._requests.get(request_id, for_update=for_update)
        if request is None:
            raise ErasureRequestNotFound()
        return request

    async def _get_pending(
        self, request_id: uuid.UUID, actor: User
    ) -> DataErasureRequest:
        request = await self._get_request(request_id, for_update=True)
        if request.status != ErasureStatus.PENDING:
            raise ErasureRequestNotPending()
        if request.subject_user_id == actor.id:
            # Nadie decide sobre su propia solicitud: lo hace otro oficial.
            raise CannotProcessOwnRequest()
        return request

    async def _notify(
        self,
        email: str | None,
        kind: PrivacyNoticeKind,
        request: DataErasureRequest,
        detail: str | None = None,
    ) -> None:
        """Mejor esfuerzo: un fallo de correo no debe deshacer una decisión ya confirmada."""
        if not email:
            return
        try:
            await self._notifier.send_privacy_notice(
                email, kind, request.id, _aware(request.due_at), detail
            )
        except Exception as exc:  # noqa: BLE001 - sin PII en logs
            logger.error(
                "privacy notice '%s' failed for request %s: %s",
                kind,
                request.id,
                type(exc).__name__,
            )

    async def _create(
        self,
        subject: User,
        *,
        channel: ErasureChannel,
        requested_by: User,
        identity_verified: bool,
        note: str | None,
    ) -> DataErasureRequest:
        if await self._requests.get_open_for_subject(subject.id) is not None:
            raise ErasureRequestAlreadyOpen()
        now = datetime.now(UTC)
        request = DataErasureRequest(
            subject_user_id=subject.id,
            status=ErasureStatus.PENDING,
            channel=channel,
            requested_by_user_id=requested_by.id,
            identity_verified=identity_verified,
            request_note=note,
            created_at=now,
            due_at=now + timedelta(days=self._settings.PRIVACY_RESPONSE_DAYS),
        )
        self._requests.add(request)
        try:
            await self._session.commit()
        except IntegrityError:  # carrera: índice único parcial
            await self._session.rollback()
            raise ErasureRequestAlreadyOpen() from None
        await self._session.refresh(request)
        logger.info(
            "erasure request %s received subject=%s channel=%s",
            request.id,
            subject.id,
            channel,
        )
        await self._notify(
            subject.email, "received", request
        )  # acuse de recibo (art. 11)
        return request

    # ------------------------------------------------------------------ titular
    async def request_self(
        self, actor: User, data: SelfErasureRequestCreate
    ) -> DataErasureRequest:
        self._verify_password(actor, data.password)
        return await self._create(
            actor,
            channel=ErasureChannel.SELF_SERVICE,
            requested_by=actor,
            identity_verified=True,
            note=data.note,
        )

    async def list_for_subject(self, actor: User) -> Sequence[DataErasureRequest]:
        return await self._requests.list_for_subject(actor.id)

    # ------------------------------------------------------------------ oficial
    async def register_for_subject(
        self, officer: User, data: OfficerErasureRequestCreate
    ) -> DataErasureRequest:
        subject = await self._users.get(data.user_id)
        if subject is None:
            raise UserNotFound()
        return await self._create(
            subject,
            channel=ErasureChannel.OFFICER,
            requested_by=officer,
            identity_verified=data.identity_verified,
            note=data.note,
        )

    async def get(self, request_id: uuid.UUID) -> DataErasureRequest:
        return await self._get_request(request_id)

    async def list(
        self, *, limit: int, offset: int, status: str | None, overdue: bool
    ) -> tuple[Sequence[DataErasureRequest], int]:
        return await self._requests.list(
            limit=limit,
            offset=offset,
            status=status,
            overdue_before=datetime.now(UTC) if overdue else None,
        )

    async def extend(
        self, actor: User, request_id: uuid.UUID, data: ExtendRequest
    ) -> DataErasureRequest:
        """Prórroga: una sola vez, hasta 30 días corridos adicionales (art. 11)."""
        request = await self._get_pending(request_id, actor)
        if request.extended:
            raise ErasureExtensionNotAllowed()
        request.extended = True
        request.extension_reason = data.reason
        request.due_at = _aware(request.created_at) + timedelta(
            days=self._settings.PRIVACY_RESPONSE_DAYS + data.additional_days
        )
        await self._session.commit()
        await self._session.refresh(request)
        subject = await self._users.get(request.subject_user_id)
        await self._notify(
            subject.email if subject else None, "extended", request, data.reason
        )
        return request

    async def reject(
        self, actor: User, request_id: uuid.UUID, data: RejectRequest
    ) -> DataErasureRequest:
        """Denegación fundada. Se informa al titular el derecho a reclamar ante la Agencia."""
        request = await self._get_pending(request_id, actor)
        request.status = ErasureStatus.REJECTED
        request.rejection_ground = data.ground
        request.resolution_note = data.justification
        request.resolved_at = datetime.now(UTC)
        request.resolved_by_user_id = actor.id
        await self._session.commit()
        await self._session.refresh(request)
        logger.info(
            "erasure request %s rejected ground=%s by=%s",
            request.id,
            data.ground,
            actor.id,
        )
        subject = await self._users.get(request.subject_user_id)
        await self._notify(
            subject.email if subject else None,
            "rejected",
            request,
            f"{data.justification}\n\n{AGENCY_COMPLAINT_NOTICE}",
        )
        return request

    async def execute(
        self, actor: User, request_id: uuid.UUID, data: ExecuteErasure
    ) -> DataErasureRequest:
        """Elimina DEFINITIVAMENTE los datos de identidad del titular. Irreversible."""
        request = await self._get_pending(request_id, actor)

        if (
            self._settings.PRIVACY_REQUIRE_FOUR_EYES
            and request.channel == ErasureChannel.OFFICER
            and request.requested_by_user_id == actor.id
        ):
            raise FourEyesRequired()
        if data.confirm_user_id != request.subject_user_id:
            raise ErasureConfirmationMismatch()
        self._verify_password(actor, data.password)

        subject = await self._users.get(request.subject_user_id)
        if subject is None:
            raise UserNotFound()
        if subject.is_superuser and subject.is_active:
            if await self._users.count_active_superusers(exclude_id=subject.id) == 0:
                raise CannotEraseLastAdmin()

        email = subject.email  # solo para notificar; no se persiste en ningún lado
        await self._session.delete(
            subject
        )  # elimina la fila y sus asignaciones de roles
        request.status = ErasureStatus.COMPLETED
        request.resolved_at = datetime.now(UTC)
        request.resolved_by_user_id = actor.id
        request.resolution_note = data.retention_review
        request.request_note = None  # texto libre posiblemente personal
        await self._session.commit()
        await self._session.refresh(request)

        logger.info(
            "erasure request %s COMPLETED subject=%s by=%s",
            request.id,
            request.subject_user_id,
            actor.id,
        )
        await self._notify(email, "completed", request)
        return request

    # ------------------------------------------------------------------ feed
    async def feed(
        self, *, since: datetime | None, limit: int
    ) -> Sequence[DataErasureRequest]:
        return await self._requests.completed_since(since, limit)
