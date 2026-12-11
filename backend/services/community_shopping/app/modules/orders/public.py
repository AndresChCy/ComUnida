"""Interfaz pública del módulo Orders.

Es lo único de Orders que otros componentes pueden importar. Delega siempre en los
services del módulo (nunca en sus repositories).
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.orders.services import privacy_service

__all__ = ["OrdersPublic", "ERASED_USER_ID"]

ERASED_USER_ID = privacy_service.ERASED_USER_ID


class OrdersPublic:
    def __init__(self, db: Session) -> None:
        self._db = db

    def erase_user_data(self, user_id: UUID) -> dict[str, int]:
        """Desvincula al usuario (supresión de datos, Ley 21.719). Idempotente."""
        return privacy_service.erase_user_data(self._db, user_id)
