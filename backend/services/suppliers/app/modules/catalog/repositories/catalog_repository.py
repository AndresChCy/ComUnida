from collections.abc import Collection
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session, selectinload

from app.modules.catalog.models.catalog_product import CatalogProduct
from app.modules.catalog.models.lot_offer import LotOffer


def _contains(column, term: str) -> ColumnElement[bool]:
    """Búsqueda 'contiene' sin distinguir mayúsculas; `%` y `_` del usuario son literales."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    return column.ilike(f"%{escaped}%", escape="\\")


class CatalogRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    # ---------------------------------------------------------------- products

    def get_product(self, product_id: UUID) -> CatalogProduct | None:
        return self._db.get(CatalogProduct, product_id)

    def list_products(
        self,
        *,
        supplier_id: UUID | None,
        category: str | None,
        name: str | None,
        only_available: bool,
        exclude_supplier_ids: Collection[UUID],
        limit: int,
        offset: int,
    ) -> list[CatalogProduct]:
        statement = select(CatalogProduct)

        if supplier_id is not None:
            statement = statement.where(CatalogProduct.supplier_id == supplier_id)

        if category is not None:
            statement = statement.where(
                func.lower(CatalogProduct.category) == category.lower()
            )

        if name is not None:
            statement = statement.where(_contains(CatalogProduct.name, name))

        if only_available:
            # Lo comprable: producto activo con al menos una oferta activa.
            statement = statement.where(
                CatalogProduct.is_active.is_(True),
                CatalogProduct.offers.any(LotOffer.is_active.is_(True)),
            )

        if exclude_supplier_ids:
            statement = statement.where(
                CatalogProduct.supplier_id.not_in(list(exclude_supplier_ids))
            )

        statement = (
            statement.order_by(CatalogProduct.name, CatalogProduct.id)
            .limit(limit)
            .offset(offset)
        )

        return list(self._db.scalars(statement))

    def add_product(self, product: CatalogProduct) -> CatalogProduct:
        return self.save_product(product)

    def save_product(self, product: CatalogProduct) -> CatalogProduct:
        self._db.add(product)
        self._db.commit()
        self._db.refresh(product)

        return product

    # ------------------------------------------------------------------ offers

    def get_offer(self, offer_id: UUID) -> LotOffer | None:
        return self._db.get(LotOffer, offer_id)

    def get_offers(self, offer_ids: Collection[UUID]) -> list[LotOffer]:
        """Ofertas con su producto cargado (para validar y fotografiar una compra)."""
        if not offer_ids:
            return []

        statement = (
            select(LotOffer)
            .where(LotOffer.id.in_(list(offer_ids)))
            .options(selectinload(LotOffer.product))
        )

        return list(self._db.scalars(statement))

    def add_offer(self, offer: LotOffer) -> LotOffer:
        return self.save_offer(offer)

    def save_offer(self, offer: LotOffer) -> LotOffer:
        self._db.add(offer)
        self._db.commit()
        self._db.refresh(offer)

        return offer
