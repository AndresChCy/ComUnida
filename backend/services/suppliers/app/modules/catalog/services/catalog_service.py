from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from app.modules.catalog.models.catalog_product import CatalogProduct
from app.modules.catalog.models.lot_offer import LotOffer
from app.modules.catalog.repositories.catalog_repository import CatalogRepository
from app.modules.suppliers.public import SuppliersPublic, SupplierSummary
from app.shared.exceptions import BusinessRuleViolation, NotFoundError
from app.shared.validation import (
    clean_currency,
    clean_text,
    page_bounds,
    parse_bool,
    parse_money,
    parse_positive_int,
    parse_quantity,
    reject_unknown_fields,
)

DEFAULT_CURRENCY = "CLP"
MAX_LOT_QUANTITY = 1_000_000

_PRODUCT_UPDATABLE = frozenset({"name", "description", "category", "brand", "is_active"})
_OFFER_UPDATABLE = frozenset({
    "quantity", "unit_of_measure", "unit_content", "content_unit",
    "total_price", "currency", "is_active",
})


@dataclass(frozen=True)
class ProductView:
    """Producto + su proveedor + sus ofertas, tal como lo consumen REST y gRPC."""

    id: UUID
    supplier: SupplierSummary
    name: str
    description: str | None
    category: str | None
    brand: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    offers: list[LotOffer]


@dataclass(frozen=True)
class PurchasableOffer:
    """Datos comerciales de una oferta en este instante.

    Es parte de la interfaz pública del módulo: PurchaseRequests lo usa para
    validar la compra y guardar el snapshot de precio y presentación.
    `is_active` ya combina oferta activa Y producto activo.
    """

    id: UUID
    supplier_id: UUID
    product_id: UUID
    product_name: str
    lot_quantity: int
    unit_of_measure: str
    unit_content: Decimal | None
    content_unit: str | None
    total_price: Decimal
    currency: str
    is_active: bool


def _clean_product_fields(values: Mapping[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}

    for field, value in values.items():
        if field == "name":
            cleaned[field] = clean_text(value, "name", max_length=150)
        elif field == "description":
            cleaned[field] = clean_text(value, "description", max_length=2000, required=False, multiline=True)
        elif field == "category":
            cleaned[field] = clean_text(value, "category", max_length=100, required=False)
        elif field == "brand":
            cleaned[field] = clean_text(value, "brand", max_length=100, required=False)
        elif field == "is_active":
            cleaned[field] = parse_bool(value, "is_active")

    return cleaned


def _clean_offer_fields(values: Mapping[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}

    for field, value in values.items():
        if field == "quantity":
            cleaned[field] = parse_positive_int(value, "quantity", maximum=MAX_LOT_QUANTITY)
        elif field == "unit_of_measure":
            cleaned[field] = clean_text(value, "unit_of_measure", max_length=50)
        elif field == "unit_content":
            # Vacío = "sin contenido declarado" (así se borra desde gRPC).
            blank = value is None or (isinstance(value, str) and not value.strip())
            cleaned[field] = None if blank else parse_quantity(value, "unit_content")
        elif field == "content_unit":
            cleaned[field] = clean_text(value, "content_unit", max_length=20, required=False)
        elif field == "total_price":
            cleaned[field] = parse_money(value, "total_price")
        elif field == "currency":
            cleaned[field] = clean_currency(value)
        elif field == "is_active":
            cleaned[field] = parse_bool(value, "is_active")

    return cleaned


def _check_content_pair(unit_content: Decimal | None, content_unit: str | None) -> None:
    if (unit_content is None) != (content_unit is None):
        raise BusinessRuleViolation(
            "unit_content and content_unit must be provided together"
        )


class CatalogService:
    def __init__(self, repository: CatalogRepository, suppliers: SuppliersPublic) -> None:
        self._repository = repository
        self._suppliers = suppliers

    # ---------------------------------------------------------------- products

    def create_product(
        self,
        supplier_id: UUID,
        *,
        name: str,
        description: str | None = None,
        category: str | None = None,
        brand: str | None = None,
    ) -> ProductView:
        values = _clean_product_fields(
            {"name": name, "description": description, "category": category, "brand": brand}
        )

        supplier = self._suppliers.get_summary(supplier_id)

        if supplier is None:
            raise NotFoundError("Supplier not found")

        product = self._repository.add_product(
            CatalogProduct(supplier_id=supplier_id, is_active=True, **values)
        )

        return self._view(product, supplier, include_inactive=True)

    def get_product(self, product_id: UUID, *, include_inactive: bool = False) -> ProductView:
        """Producto con sus ofertas.

        Por defecto solo lo comprable: un producto inactivo (o de un proveedor
        inactivo) se trata como inexistente y solo se listan las ofertas activas.
        """
        product = self._repository.get_product(product_id)

        if product is None:
            raise NotFoundError("Product not found")

        supplier = self._suppliers.get_summary(product.supplier_id)
        assert supplier is not None  # la clave foránea lo garantiza

        if not include_inactive and not (product.is_active and supplier.is_active):
            raise NotFoundError("Product not found")

        return self._view(product, supplier, include_inactive=include_inactive)

    def list_catalog(
        self,
        *,
        supplier_id: UUID | None = None,
        category: str | None = None,
        name: str | None = None,
        include_inactive: bool = False,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[ProductView]:
        """Catálogo unificado de todos los proveedores, cada producto con su proveedor.

        Por defecto solo muestra lo comprable: productos activos, de proveedores
        activos, con al menos una oferta activa.
        """
        limit, offset = page_bounds(limit, offset)
        category = clean_text(category, "category", max_length=100, required=False)
        name = clean_text(name, "name", max_length=150, required=False)

        excluded = set() if include_inactive else self._suppliers.inactive_ids()

        products = self._repository.list_products(
            supplier_id=supplier_id,
            category=category,
            name=name,
            only_available=not include_inactive,
            exclude_supplier_ids=excluded,
            limit=limit,
            offset=offset,
        )

        suppliers = self._suppliers.summaries_by_id({p.supplier_id for p in products})

        return [
            self._view(product, suppliers[product.supplier_id], include_inactive=include_inactive)
            for product in products
        ]

    def update_product(self, product_id: UUID, changes: Mapping[str, Any]) -> ProductView:
        reject_unknown_fields(dict(changes), _PRODUCT_UPDATABLE)
        values = _clean_product_fields(changes)

        product = self._require_product(product_id)

        for field, value in values.items():
            setattr(product, field, value)

        product = self._repository.save_product(product)

        return self._view(product, self._supplier_of(product), include_inactive=True)

    def deactivate_product(self, product_id: UUID) -> ProductView:
        """Desactiva sin borrar (idempotente). Las solicitudes previas no cambian."""
        product = self._require_product(product_id)

        if product.is_active:
            product.is_active = False
            product = self._repository.save_product(product)

        return self._view(product, self._supplier_of(product), include_inactive=True)

    # ------------------------------------------------------------------ offers

    def create_offer(
        self,
        product_id: UUID,
        *,
        quantity: int,
        unit_of_measure: str,
        total_price: Any,
        unit_content: Any = None,
        content_unit: str | None = None,
        currency: str | None = None,
    ) -> LotOffer:
        values = _clean_offer_fields({
            "quantity": quantity,
            "unit_of_measure": unit_of_measure,
            "unit_content": unit_content,
            "content_unit": content_unit,
            "total_price": total_price,
            "currency": currency or DEFAULT_CURRENCY,
        })
        _check_content_pair(values["unit_content"], values["content_unit"])

        # Regla: no se registran ofertas para productos inexistentes.
        self._require_product(product_id)

        return self._repository.add_offer(
            LotOffer(product_id=product_id, is_active=True, **values)
        )

    def update_offer(self, offer_id: UUID, changes: Mapping[str, Any]) -> LotOffer:
        reject_unknown_fields(dict(changes), _OFFER_UPDATABLE)
        values = _clean_offer_fields(changes)

        offer = self._require_offer(offer_id)

        _check_content_pair(
            values.get("unit_content", offer.unit_content),
            values.get("content_unit", offer.content_unit),
        )

        # Cambiar precio o presentación NO altera solicitudes ya creadas: ellas
        # guardan su propio snapshot.
        for field, value in values.items():
            setattr(offer, field, value)

        return self._repository.save_offer(offer)

    def deactivate_offer(self, offer_id: UUID) -> LotOffer:
        offer = self._require_offer(offer_id)

        if offer.is_active:
            offer.is_active = False
            offer = self._repository.save_offer(offer)

        return offer

    # --------------------------------------- consulta para otros módulos (public)

    def get_purchasable_offers(self, offer_ids: Sequence[UUID]) -> list[PurchasableOffer]:
        """Ofertas existentes entre las pedidas (las que no existen simplemente faltan)."""
        return [
            PurchasableOffer(
                id=offer.id,
                supplier_id=offer.product.supplier_id,
                product_id=offer.product_id,
                product_name=offer.product.name,
                lot_quantity=offer.quantity,
                unit_of_measure=offer.unit_of_measure,
                unit_content=offer.unit_content,
                content_unit=offer.content_unit,
                total_price=offer.total_price,
                currency=offer.currency,
                is_active=offer.is_active and offer.product.is_active,
            )
            for offer in self._repository.get_offers(set(offer_ids))
        ]

    # ----------------------------------------------------------------- helpers

    def _require_product(self, product_id: UUID) -> CatalogProduct:
        product = self._repository.get_product(product_id)

        if product is None:
            raise NotFoundError("Product not found")

        return product

    def _require_offer(self, offer_id: UUID) -> LotOffer:
        offer = self._repository.get_offer(offer_id)

        if offer is None:
            raise NotFoundError("Lot offer not found")

        return offer

    def _supplier_of(self, product: CatalogProduct) -> SupplierSummary:
        supplier = self._suppliers.get_summary(product.supplier_id)
        assert supplier is not None  # la clave foránea lo garantiza

        return supplier

    @staticmethod
    def _view(
        product: CatalogProduct,
        supplier: SupplierSummary,
        *,
        include_inactive: bool,
    ) -> ProductView:
        offers = [
            offer for offer in product.offers if include_inactive or offer.is_active
        ]

        return ProductView(
            id=product.id,
            supplier=supplier,
            name=product.name,
            description=product.description,
            category=product.category,
            brand=product.brand,
            is_active=product.is_active,
            created_at=product.created_at,
            updated_at=product.updated_at,
            offers=offers,
        )
