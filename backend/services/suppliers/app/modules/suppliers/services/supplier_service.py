from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.modules.suppliers.models.supplier import Supplier
from app.modules.suppliers.repositories.supplier_repository import SupplierRepository
from app.shared.exceptions import NotFoundError
from app.shared.validation import (
    clean_email,
    clean_text,
    page_bounds,
    parse_bool,
    reject_unknown_fields,
)

_UPDATABLE_FIELDS = frozenset({"name", "rut", "email", "phone", "address", "is_active"})


@dataclass(frozen=True)
class SupplierSummary:
    """Lo mínimo que otros módulos necesitan saber de un proveedor.

    Es parte de la interfaz pública del módulo (`public.py`): Catalog y
    PurchaseRequests nunca reciben el modelo ORM de otro módulo.
    """

    id: UUID
    name: str
    email: str
    is_active: bool


def _summary(supplier: Supplier) -> SupplierSummary:
    return SupplierSummary(
        id=supplier.id,
        name=supplier.name,
        email=supplier.email,
        is_active=supplier.is_active,
    )


def _clean_fields(values: Mapping[str, Any]) -> dict[str, Any]:
    """Valida y normaliza los campos presentes. Texto vacío en un opcional = borrar."""
    cleaned: dict[str, Any] = {}

    for field, value in values.items():
        if field == "name":
            cleaned[field] = clean_text(value, "name", max_length=150)
        elif field == "email":
            cleaned[field] = clean_email(value)
        elif field == "rut":
            cleaned[field] = clean_text(value, "rut", max_length=20, required=False)
        elif field == "phone":
            cleaned[field] = clean_text(value, "phone", max_length=30, required=False)
        elif field == "address":
            cleaned[field] = clean_text(value, "address", max_length=300, required=False)
        elif field == "is_active":
            cleaned[field] = parse_bool(value, "is_active")

    return cleaned


class SupplierService:
    def __init__(self, repository: SupplierRepository) -> None:
        self._repository = repository

    def create_supplier(
        self,
        *,
        name: str,
        email: str,
        rut: str | None = None,
        phone: str | None = None,
        address: str | None = None,
    ) -> Supplier:
        values = _clean_fields({"name": name, "email": email, "rut": rut, "phone": phone, "address": address})

        return self._repository.add(Supplier(**values, is_active=True))

    def get_supplier(self, supplier_id: UUID) -> Supplier:
        supplier = self._repository.get_by_id(supplier_id)

        if supplier is None:
            raise NotFoundError("Supplier not found")

        return supplier

    def list_suppliers(
        self,
        *,
        include_inactive: bool = False,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[Supplier]:
        limit, offset = page_bounds(limit, offset)

        return self._repository.list_suppliers(include_inactive=include_inactive, limit=limit, offset=offset)

    def update_supplier(self, supplier_id: UUID, changes: Mapping[str, Any]) -> Supplier:
        """Actualización parcial: solo cambia los campos presentes en `changes`."""
        reject_unknown_fields(dict(changes), _UPDATABLE_FIELDS)
        values = _clean_fields(changes)

        supplier = self.get_supplier(supplier_id)

        for field, value in values.items():
            setattr(supplier, field, value)

        return self._repository.save(supplier)

    def deactivate_supplier(self, supplier_id: UUID) -> Supplier:
        """Desactiva sin borrar (idempotente). Sus productos y solicitudes se conservan."""
        supplier = self.get_supplier(supplier_id)

        if supplier.is_active:
            supplier.is_active = False
            supplier = self._repository.save(supplier)

        return supplier

    # --- Consultas para otros módulos (se exponen vía public.py) --------------

    def get_summary(self, supplier_id: UUID) -> SupplierSummary | None:
        supplier = self._repository.get_by_id(supplier_id)

        return None if supplier is None else _summary(supplier)

    def summaries_by_id(self, supplier_ids: Collection[UUID]) -> dict[UUID, SupplierSummary]:
        return {s.id: _summary(s) for s in self._repository.get_many(set(supplier_ids))}

    def inactive_ids(self) -> set[UUID]:
        return self._repository.inactive_ids()
