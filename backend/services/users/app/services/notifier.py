"""Puerto de notificaciones (correo de verificación / restablecimiento de contraseña).

Users Service no envía correos por sí mismo: define el contrato ``UserNotifier`` y el
despliegue inyecta una implementación (SMTP, SES, cola de mensajes, ...). La implementación
por defecto SOLO registra el evento (con el id de usuario, nunca el token ni el correo).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Literal, Protocol

from app.models.user import User

logger = logging.getLogger(__name__)


PrivacyNoticeKind = Literal["received", "extended", "rejected", "completed"]


class UserNotifier(Protocol):
    async def send_verification(self, user: User, token: str) -> None: ...

    async def send_privacy_notice(
        self,
        email: str,
        kind: PrivacyNoticeKind,
        request_id: uuid.UUID,
        due_at: datetime | None,
        detail: str | None,
    ) -> None:
        """Comunicación al TITULAR sobre su solicitud de supresión (acuse, prórroga, decisión).

        Recibe el correo explícitamente porque, al completarse la supresión, el usuario ya no
        existe. La implementación NO debe registrar ``email`` ni ``detail`` en logs.
        """
        ...

    async def send_password_reset(self, user: User, token: str) -> None: ...


class LoggingNotifier:
    async def send_verification(self, user: User, token: str) -> None:
        logger.info(
            "verification token issued for user_id=%s (no notifier configured)", user.id
        )

    async def send_password_reset(self, user: User, token: str) -> None:
        logger.info(
            "password reset token issued for user_id=%s (no notifier configured)",
            user.id,
        )


_notifier: UserNotifier = LoggingNotifier()


def get_notifier() -> UserNotifier:
    """Dependencia FastAPI (sobrescribible con ``app.dependency_overrides``)."""
    return _notifier


def set_notifier(notifier: UserNotifier) -> None:
    global _notifier
    _notifier = notifier
