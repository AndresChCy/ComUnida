"""Interfaz pública del módulo Suppliers.

Es lo único de Suppliers que otros módulos (Catalog, PurchaseRequests) pueden
importar. Delega siempre en los services del módulo (nunca en sus repositories).
"""

from collections.abc import Collection
from uuid import UUID

from app.modules.suppliers.services.supplier_service import SupplierService, SupplierSummary

__all__ = ["SuppliersPublic", "SupplierSummary"]


class SuppliersPublic:
    def __init__(self, service: SupplierService) -> None:
        self._service = service

    def get_summary(self, supplier_id: UUID) -> SupplierSummary | None:
        """El proveedor (activo o no), o None si no existe."""
        return self._service.get_summary(supplier_id)

    def summaries_by_id(self, supplier_ids: Collection[UUID]) -> dict[UUID, SupplierSummary]:
        """Varios proveedores de una vez (evita una consulta por producto)."""
        return self._service.summaries_by_id(supplier_ids)

    def inactive_ids(self) -> set[UUID]:
        """Ids de los proveedores desactivados (para ocultarlos del catálogo)."""
        return self._service.inactive_ids()
