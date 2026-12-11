"""Interfaz pública del módulo Catalog.

Es lo único de Catalog que otros módulos (PurchaseRequests) pueden importar.
Delega siempre en los services del módulo (nunca en sus repositories).
"""

from collections.abc import Sequence
from uuid import UUID

from app.modules.catalog.services.catalog_service import CatalogService, PurchasableOffer

__all__ = ["CatalogPublic", "PurchasableOffer"]


class CatalogPublic:
    def __init__(self, service: CatalogService) -> None:
        self._service = service

    def get_purchasable_offers(self, offer_ids: Sequence[UUID]) -> list[PurchasableOffer]:
        """Datos comerciales vigentes de las ofertas pedidas.

        Las ofertas inexistentes no aparecen en el resultado; decidir qué hacer
        con ellas le corresponde al llamador.
        """
        return self._service.get_purchasable_offers(offer_ids)
