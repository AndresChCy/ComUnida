from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.modules.catalog.models.product import Product
from app.modules.catalog.schemas.product import ProductLotResponse, ProductResponse
from app.modules.catalog.services import catalog_service
from app.shared.database import get_db
from app.shared.schemas import error_responses

router = APIRouter(tags=["Catalog"])


def _to_response(product: Product) -> ProductResponse:
    return ProductResponse(
        id=product.id,
        name=product.name,
        brand=product.brand,
        description=product.description,
        category=product.category,
        presentation=product.presentation,
        origin=product.origin,
        barcode=product.barcode,
        shelf_life_days=product.shelf_life_days,
        storage=product.storage,
        unit=product.unit,
        content_amount=product.content_amount,
        content_unit=product.content_unit,
        image_url=product.image_url,
        lots=[
            ProductLotResponse(
                id=lot.id,
                units=lot.units,
                price=lot.price,
                reference_unit_price=catalog_service.reference_unit_price(lot),
                total_content=catalog_service.total_content(product, lot),
            )
            for lot in catalog_service.active_lots(product)
        ],
    )


@router.get(
    "/products",
    response_model=list[ProductResponse],
    operation_id="list_products",
    summary="Listar los productos del catálogo",
)
def list_products(
    category: str | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
):
    return [_to_response(p) for p in catalog_service.list_products(db, category, q)]


@router.get(
    "/products/{product_id}",
    response_model=ProductResponse,
    operation_id="get_product",
    summary="Obtener un producto del catálogo",
    responses=error_responses(404),
)
def get_product(product_id: str, db: Session = Depends(get_db)):
    return _to_response(catalog_service.get_product(db, product_id))
