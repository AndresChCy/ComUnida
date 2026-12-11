from collections.abc import Collection
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.suppliers.models.supplier import Supplier


class SupplierRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, supplier_id: UUID) -> Supplier | None:
        return self._db.get(Supplier, supplier_id)

    def get_many(self, supplier_ids: Collection[UUID]) -> list[Supplier]:
        if not supplier_ids:
            return []

        return list(
            self._db.scalars(select(Supplier).where(Supplier.id.in_(list(supplier_ids))))
        )

    def list_suppliers(self, *, include_inactive: bool, limit: int, offset: int) -> list[Supplier]:
        statement = select(Supplier)

        if not include_inactive:
            statement = statement.where(Supplier.is_active.is_(True))

        statement = statement.order_by(Supplier.name, Supplier.id).limit(limit).offset(offset)

        return list(self._db.scalars(statement))

    def inactive_ids(self) -> set[UUID]:
        return set(self._db.scalars(select(Supplier.id).where(Supplier.is_active.is_(False))))

    def add(self, supplier: Supplier) -> Supplier:
        return self.save(supplier)

    def save(self, supplier: Supplier) -> Supplier:
        self._db.add(supplier)
        self._db.commit()
        self._db.refresh(supplier)

        return supplier
