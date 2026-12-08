from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.catalog.models.product import Product


def get_by_id(db: Session, product_id: str) -> Product | None:
    return db.get(Product, product_id)


def list_active(
    db: Session,
    category: str | None = None,
    search: str | None = None,
) -> list[Product]:
    statement = select(Product).where(Product.is_active.is_(True))

    if category is not None:
        statement = statement.where(Product.category == category)

    if search:
        pattern = f"%{search.lower()}%"
        statement = statement.where(
            func.lower(Product.name).like(pattern)
            | func.lower(func.coalesce(Product.brand, "")).like(pattern)
        )

    return list(db.scalars(statement.order_by(Product.category, Product.name)))


def count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Product)) or 0


def add_all(db: Session, products: list[Product]) -> None:
    db.add_all(products)
    db.commit()
