"""Interfaz pública del módulo Catalog.

Es lo único de Catalog que otros módulos (Orders) pueden importar. Delega
siempre en los services del módulo (nunca en sus repositories) y entrega datos
simples, no modelos de base de datos.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.modules.catalog.services import catalog_service

__all__ = ["CatalogPublic", "ProductInfo"]


@dataclass(frozen=True)
class ProductInfo:
    """Un producto con el lote elegido, listo para calcular su precio."""

    id: str
    name: str
    unit: str
    lot_id: str
    lot_units: int
    lot_price: int
    # Contenido de cada unidad (G o ML); None si no se declara.
    content_amount: int | None
    content_unit: str | None
    image_url: str | None


class CatalogPublic:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_product(self, product_id: str, lot_id: str | None = None) -> ProductInfo | None:
        """El producto activo con el lote indicado, o None si no existe o está inactivo.

        Si no se indica lote y el producto tiene uno solo, se usa ese. Lanza
        NotFoundError si el lote no existe y BusinessRuleViolation si hay
        varios lotes y no se indicó cuál (o si no queda ninguno disponible).
        """
        product = catalog_service.find_active_product(self._db, product_id)

        if product is None:
            return None

        lot = catalog_service.select_lot(product, lot_id)

        return ProductInfo(
            id=product.id,
            name=product.name,
            unit=product.unit.value,
            lot_id=lot.id,
            lot_units=lot.units,
            lot_price=lot.price,
            content_amount=product.content_amount,
            content_unit=product.content_unit.value if product.content_unit else None,
            image_url=product.image_url,
        )
