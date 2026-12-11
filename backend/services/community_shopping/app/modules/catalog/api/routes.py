from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_catalog_service
from app.modules.catalog.schemas.catalog import CatalogProductResponse
from app.modules.catalog.services.catalog_service import CatalogService
from app.shared.schemas import error_responses

router = APIRouter(tags=["Catalog"])


@router.get(
    "/catalog",
    response_model=list[CatalogProductResponse],
    operation_id="list_catalog",
    summary="Catálogo de productos de los proveedores",
    responses=error_responses(401, 501, 503)
)
def list_catalog(
    supplier_id: UUID | None = None,
    category: str | None = None,
    name: str | None = Query(default=None, description="Contiene, sin distinguir mayúsculas"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    service: CatalogService = Depends(get_catalog_service)
):
    products = service.list_products(
        supplier_id=supplier_id,
        category=category,
        name=name,
        limit=limit,
        offset=offset,
    )

    return [CatalogProductResponse.model_validate(product) for product in products]


@router.get(
    "/catalog/{product_id}",
    response_model=CatalogProductResponse,
    operation_id="get_catalog_product",
    summary="Obtener un producto del catálogo con sus lotes",
    responses=error_responses(401, 404, 501, 503)
)
def get_catalog_product(
    product_id: UUID,
    service: CatalogService = Depends(get_catalog_service)
):
    return CatalogProductResponse.model_validate(service.get_product(product_id))
