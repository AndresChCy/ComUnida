from uuid import UUID

from app.shared.exceptions import NotFoundError
from app.shared.suppliers_client import CatalogProduct, SuppliersClient


class CatalogService:
    """Fachada de SOLO LECTURA del catálogo de Suppliers.

    El catálogo (proveedores, productos, lotes y precios) lo administra Suppliers;
    este servicio no guarda nada de él. La fachada existe porque el frontend solo
    habla con Community Shopping y la API de Suppliers es privada: así obtiene
    ids reales de producto para armar pedidos (`OrderCreate.items[].product_id`).
    """

    def __init__(self, suppliers: SuppliersClient) -> None:
        self._suppliers = suppliers

    def list_products(
        self,
        *,
        supplier_id: UUID | None,
        category: str | None,
        name: str | None,
        limit: int,
        offset: int,
    ) -> list[CatalogProduct]:
        return self._suppliers.list_catalog(
            supplier_id=supplier_id,
            category=category,
            name=name,
            limit=limit,
            offset=offset,
        )

    def get_product(self, product_id: UUID) -> CatalogProduct:
        product = self._suppliers.get_product(product_id)

        if product is None:
            raise NotFoundError("Product not found in the catalog")

        return product
