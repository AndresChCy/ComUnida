"""Aplica aquí las supresiones de datos que Users ya ejecutó (Ley 21.719).

Users Service es la fuente de verdad de identidad y publica un *feed* con los usuarios
suprimidos. Cada microservicio debe borrar SUS datos de esos usuarios: Users no puede hacerlo
por ellos. Este módulo consume el feed (`GET /api/v1/privacy/erasures`, scope
`erasure:read-feed`) y es seguro repetirlo: cada paso es idempotente.
"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

import httpx2
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.communities.public import CommunitiesPublic
from app.modules.orders.public import OrdersPublic
from app.shared.exceptions import ServiceUnavailableError
from app.shared.privacy_log import ErasureLog
from app.shared.users_client import ServiceTokenSource, json_object

logger = logging.getLogger(__name__)

_FEED_PATH = "/api/v1/privacy/erasures"
_FEED_SCOPE = "erasure:read-feed"
_PAGE_SIZE = 200


@dataclass(frozen=True)
class ErasedUser:
    request_id: UUID
    user_id: UUID
    completed_at: datetime


class ErasureFeedClient:
    def __init__(
        self,
        base_url: str,
        client_id: str,
        client_secret: str,
        *,
        timeout: float = 5.0,
        http_client: httpx2.Client | None = None,
        clock=time.monotonic,
    ) -> None:
        self._http = http_client or httpx2.Client(base_url=base_url.rstrip("/"), timeout=timeout)
        self._tokens = ServiceTokenSource(self._http, client_id, client_secret, _FEED_SCOPE, clock=clock)

    def fetch(self, since: datetime | None, limit: int = _PAGE_SIZE) -> list[ErasedUser]:
        params: dict = {"limit": limit}
        if since is not None:
            params["since"] = since.isoformat()

        response = self._get(params, force_new_token=False)
        if response.status_code == 401:
            response = self._get(params, force_new_token=True)

        if response.status_code != 200:
            logger.error("Erasure feed failed: HTTP %s", response.status_code)
            raise ServiceUnavailableError("Users erasure feed returned an unexpected response")

        try:
            return [
                ErasedUser(
                    request_id=UUID(item["request_id"]),
                    user_id=UUID(item["user_id"]),
                    completed_at=datetime.fromisoformat(item["completed_at"].replace("Z", "+00:00")),
                )
                for item in response.json()
            ]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ServiceUnavailableError("Users erasure feed returned an invalid body") from exc

    def _get(self, params: dict, *, force_new_token: bool) -> httpx2.Response:
        token = self._tokens.get(force=force_new_token)
        try:
            return self._http.get(_FEED_PATH, params=params, headers={"Authorization": f"Bearer {token}"})
        except httpx2.HTTPError as exc:
            logger.error("Users unreachable (feed): %s", type(exc).__name__)
            raise ServiceUnavailableError("Users service is unreachable") from exc


@dataclass
class SyncResult:
    processed: int = 0
    skipped: int = 0


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def sync_once(
    db: Session,
    feed: ErasureFeedClient,
    communities: CommunitiesPublic,
    orders: OrdersPublic,
    *,
    page_size: int = _PAGE_SIZE,
) -> SyncResult:
    """Un ciclo completo: pide al feed lo posterior al último aplicado y lo aplica."""
    result = SyncResult()
    last = db.scalar(select(func.max(ErasureLog.completed_at)))
    since = _as_utc(last) if last is not None else None

    while True:
        items = feed.fetch(since, page_size)

        for item in items:
            if db.get(ErasureLog, item.request_id) is not None:  # `since` es inclusivo
                result.skipped += 1
                continue

            counts = {**communities.erase_user_data(item.user_id), **orders.erase_user_data(item.user_id)}
            db.add(ErasureLog(request_id=item.request_id, completed_at=item.completed_at, **counts))
            db.commit()
            result.processed += 1
            # Solo identificadores opacos y contadores: ni el id del usuario.
            logger.info("erasure %s applied: %s", item.request_id, counts)

        if len(items) < page_size:
            return result

        next_since = _as_utc(items[-1].completed_at)
        if next_since == since:
            raise RuntimeError(
                "El feed no avanza: más registros con el mismo instante que el tamaño de página"
            )
        since = next_since


def run_forever(make_session, feed, interval_seconds: int, stop=lambda: False, sleep=time.sleep) -> None:
    """Bucle del proceso de sincronización: un fallo de Users solo reintenta en el próximo ciclo."""
    while not stop():
        try:
            with make_session() as db:
                outcome = sync_once(db, feed, CommunitiesPublic(db), OrdersPublic(db))
            if outcome.processed:
                logger.info("privacy sync: %s erasures applied", outcome.processed)
        except ServiceUnavailableError as exc:
            logger.warning("privacy sync postponed: %s", exc.message)
        except Exception:  # noqa: BLE001 - el proceso no debe morir por un ciclo fallido
            logger.exception("privacy sync cycle failed")
        sleep(interval_seconds)
