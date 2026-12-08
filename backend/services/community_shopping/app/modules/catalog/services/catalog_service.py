from sqlalchemy.orm import Session

from app.modules.catalog.models.product import Product, ProductLot
from app.modules.catalog.repositories import product_repository
from app.shared.exceptions import BusinessRuleViolation, NotFoundError


def find_active_product(db: Session, product_id: str) -> Product | None:
    """El producto si existe y está activo; si no, None."""
    product = product_repository.get_by_id(db, product_id)

    if product is None or not product.is_active:
        return None

    return product


def get_product(db: Session, product_id: str) -> Product:
    product = find_active_product(db, product_id)

    if product is None:
        raise NotFoundError("Product not found")

    return product


def list_products(
    db: Session,
    category: str | None = None,
    search: str | None = None,
) -> list[Product]:
    return product_repository.list_active(db, category, search)


def active_lots(product: Product) -> list[ProductLot]:
    """Lotes disponibles del producto, del más chico al más grande."""
    return [lot for lot in product.lots if lot.is_active]


def select_lot(product: Product, lot_id: str | None) -> ProductLot:
    """El lote pedido; si no se indica y el producto tiene uno solo, ese."""
    lots = active_lots(product)

    if not lots:
        raise BusinessRuleViolation(f"Product has no available lots: {product.id}")

    if lot_id is not None:
        for lot in lots:
            if lot.id == lot_id:
                return lot

        raise NotFoundError(f"Lot not found: {lot_id}")

    if len(lots) > 1:
        raise BusinessRuleViolation(
            f"lot_id is required: product {product.id} is sold in several lots"
        )

    return lots[0]


def reference_unit_price(lot: ProductLot) -> int:
    """Precio por unidad sin envío, redondeado hacia arriba."""
    return -(-lot.price // lot.units)


def total_content(product: Product, lot: ProductLot) -> int | None:
    """Contenido total del lote (unidades × contenido de cada una), en G o ML."""
    if product.content_amount is None:
        return None

    return lot.units * product.content_amount
