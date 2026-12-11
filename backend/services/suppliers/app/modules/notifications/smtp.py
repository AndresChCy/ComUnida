"""Transporte SMTP (sincrónico, con timeout).

En desarrollo apunta a Mailpit (docker-compose), que captura los correos sin
entregarlos. Es la única pieza que conoce SMTP.
"""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from app.shared.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)


class EmailSender(Protocol):
    def send(self, message: EmailMessage) -> None: ...


class SmtpEmailSender:
    def __init__(
        self,
        host: str,
        port: int,
        *,
        username: str | None = None,
        password: str | None = None,
        starttls: bool = False,
        use_ssl: bool = False,
        timeout: float = 10.0,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._starttls = starttls
        self._use_ssl = use_ssl
        self._timeout = timeout

    def send(self, message: EmailMessage) -> None:
        try:
            if self._use_ssl:
                smtp = smtplib.SMTP_SSL(
                    self._host,
                    self._port,
                    timeout=self._timeout,
                    context=ssl.create_default_context(),
                )
            else:
                smtp = smtplib.SMTP(self._host, self._port, timeout=self._timeout)

            with smtp:
                if self._starttls and not self._use_ssl:
                    smtp.starttls(context=ssl.create_default_context())

                if self._username:
                    smtp.login(self._username, self._password or "")

                smtp.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            # El detalle (host, respuesta del servidor) queda en el log; al
            # llamador solo le llega un mensaje genérico.
            logger.error(
                "SMTP delivery failed (%s:%s): %s: %s",
                self._host,
                self._port,
                type(exc).__name__,
                exc,
            )
            raise ExternalServiceError("Could not send the purchase request email") from exc
