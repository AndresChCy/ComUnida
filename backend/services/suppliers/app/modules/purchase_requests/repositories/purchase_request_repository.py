from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.purchase_requests.models.purchase_request import (
    PurchaseRequest,
    PurchaseRequestStatus,
)


class PurchaseRequestRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, request_id: UUID) -> PurchaseRequest | None:
        return self._db.get(PurchaseRequest, request_id)

    def get_for_update(self, request_id: UUID) -> PurchaseRequest | None:
        """Lee la solicitud bloqueando su fila hasta el próximo commit/rollback.

        Serializa los envíos y cambios de estado simultáneos de una misma
        solicitud: el segundo espera, ve el estado ya actualizado y no duplica
        el correo (en PostgreSQL: FOR UPDATE).
        """
        statement = (
            select(PurchaseRequest)
            .where(PurchaseRequest.id == request_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return self._db.scalar(statement)

    def list_requests(
        self,
        *,
        supplier_id: UUID | None,
        status: PurchaseRequestStatus | None,
        source_order_id: UUID | None,
        limit: int,
        offset: int,
    ) -> list[PurchaseRequest]:
        statement = select(PurchaseRequest)

        if supplier_id is not None:
            statement = statement.where(PurchaseRequest.supplier_id == supplier_id)

        if status is not None:
            statement = statement.where(PurchaseRequest.status == status)

        if source_order_id is not None:
            statement = statement.where(PurchaseRequest.source_order_id == source_order_id)

        statement = (
            statement.order_by(PurchaseRequest.created_at.desc(), PurchaseRequest.id)
            .limit(limit)
            .offset(offset)
        )

        return list(self._db.scalars(statement))

    def add(self, request: PurchaseRequest) -> PurchaseRequest:
        """Guarda la solicitud y todas sus líneas en UNA transacción."""
        return self.save(request)

    def save(self, request: PurchaseRequest) -> PurchaseRequest:
        self._db.add(request)
        self._db.commit()
        self._db.refresh(request)

        return request
