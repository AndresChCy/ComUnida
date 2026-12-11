"""Procesos de línea de comandos.

    python -m app.cli privacy-sync --once            # un ciclo (cron)
    python -m app.cli privacy-sync                   # bucle (contenedor dedicado)
"""

import argparse
import logging
import signal
import sys

from app.shared.config import get_settings
from app.shared.database import SessionLocal
from app.shared.exceptions import ServiceUnavailableError
from app.shared.privacy_sync import ErasureFeedClient, run_forever, sync_once


def _feed_client() -> ErasureFeedClient:
    settings = get_settings()
    settings.validate_runtime()

    if settings.demo_users:
        raise SystemExit("privacy-sync no tiene sentido en modo demostración (DEMO_USERS=true)")

    return ErasureFeedClient(
        settings.users_service_url,
        settings.privacy_client_id or settings.users_client_id,
        settings.privacy_client_secret() or settings.users_secret(),
        timeout=settings.users_timeout_seconds * 2,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="community-shopping")
    sub = parser.add_subparsers(dest="command", required=True)
    sync = sub.add_parser("privacy-sync", help="Aplica las supresiones de datos publicadas por Users")
    sync.add_argument("--once", action="store_true", help="Un solo ciclo y termina")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    feed = _feed_client()

    if args.once:
        from app.modules.communities.public import CommunitiesPublic
        from app.modules.orders.public import OrdersPublic

        try:
            with SessionLocal() as db:
                outcome = sync_once(db, feed, CommunitiesPublic(db), OrdersPublic(db))
        except ServiceUnavailableError as exc:
            print(f"Users no disponible: {exc.message}", file=sys.stderr)
            return 1
        print(f"processed={outcome.processed} skipped={outcome.skipped}")
        return 0

    stopping = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stopping.update(flag=True))
    signal.signal(signal.SIGINT, lambda *_: stopping.update(flag=True))
    run_forever(SessionLocal, feed, get_settings().privacy_sync_interval_seconds, stop=lambda: stopping["flag"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
