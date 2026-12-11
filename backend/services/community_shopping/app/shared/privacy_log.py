"""Registro local de supresiones aplicadas (rendición de cuentas + cursor del feed).

NO guarda el id del usuario suprimido: solo el id de la solicitud de Users (opaco), cuándo
se completó allí, cuándo se aplicó aquí y cuántos registros se desvincularon.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ErasureLog(Base):
    __tablename__ = "erasure_log"

    request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    memberships_removed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    communities_unlinked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    participations_anonymized: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    participations_withdrawn: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    orders_unlinked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
