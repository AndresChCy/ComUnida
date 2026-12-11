from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_catalog_service, require_permission
from app.modules.catalog.schemas.catalog import (
    LotOfferResponse,
    OfferCreate,
    OfferUpdate,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)
from app.modules.catalog.services.catalog_service import CatalogService
from app.shared.schemas import error_responses
from app.shared.security import Permission

router = APIRouter(tags=["Catálogo"])

_READ = [Depends(require_permission(Permission.CATALOG_READ))]
_WRITE = [Depends(require_permission(Permission.CATALOG_WRITE))]


@router.get(
    "/catalog",
    response_model=list[ProductResponse],
    operation_id="list_catalog",
    summary="Catálogo unificado de todos los proveedores",
    description=(
        "Cada producto trae su proveedor y sus ofertas de lote. Por defecto solo muestra "
        "lo comprable (producto activo, proveedor activo y al menos una oferta activa); "
        "`include_inactive=true` muestra todo. Productos de distintos proveedores nunca "
        "se agrupan."
    ),
    responses=error_responses(),
    dependencies=_READ,
)
def list_catalog(
    supplier_id: UUID | None = None,
    category: str | None = None,
    name: str | None = Query(default=None, description="Contiene, sin distinguir mayúsculas"),
    include_inactive: bool = False,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    service: CatalogService = Depends(get_catalog_service),
):
    views = service.list_catalog(
        supplier_id=supplier_id,
        category=category,
        name=name,
        include_inactive=include_inactive,
        limit=limit,
        offset=offset,
    )

    return [ProductResponse.model_validate(view) for view in views]


@router.get(
    "/catalog/{product_id}",
    response_model=ProductResponse,
    operation_id="get_catalog_product",
    summary="Consultar un producto con sus ofertas",
    responses=error_responses(404),
    dependencies=_READ,
)
def get_catalog_product(
    product_id: UUID,
    include_inactive: bool = False,
    service: CatalogService = Depends(get_catalog_service),
):
    return ProductResponse.model_validate(
        service.get_product(product_id, include_inactive=include_inactive)
    )


@router.post(
    "/suppliers/{supplier_id}/products",
    response_model=ProductResponse,
    status_code=201,
    operation_id="create_product",
    summary="Registrar un producto de un proveedor",
    responses=error_responses(404),
    dependencies=_WRITE,
)
def create_product(
    supplier_id: UUID,
    data: ProductCreate,
    service: CatalogService = Depends(get_catalog_service),
):
    return ProductResponse.model_validate(service.create_product(supplier_id, **data.model_dump()))


@router.patch(
    "/products/{product_id}",
    response_model=ProductResponse,
    operation_id="update_product",
    summary="Editar un producto (parcial)",
    responses=error_responses(404),
    dependencies=_WRITE,
)
def update_product(
    product_id: UUID,
    data: ProductUpdate,
    service: CatalogService = Depends(get_catalog_service),
):
    return ProductResponse.model_validate(
        service.update_product(product_id, data.model_dump(exclude_unset=True))
    )


@router.delete(
    "/products/{product_id}",
    response_model=ProductResponse,
    operation_id="deactivate_product",
    summary="Desactivar un producto",
    description="No borra registros ni altera solicitudes anteriores. Idempotente.",
    responses=error_responses(404),
    dependencies=_WRITE,
)
def deactivate_product(
    product_id: UUID,
    service: CatalogService = Depends(get_catalog_service),
):
    return ProductResponse.model_validate(service.deactivate_product(product_id))


@router.post(
    "/products/{product_id}/offers",
    response_model=LotOfferResponse,
    status_code=201,
    operation_id="create_offer",
    summary="Crear una oferta de lote para un producto",
    description=(
        "Un producto puede tener varias ofertas, cada una con su cantidad y precio. "
        "`quantity` son las unidades del lote, `unit_content` el contenido de cada "
        "unidad y `total_price` el precio de todo el lote."
    ),
    responses=error_responses(404),
    dependencies=_WRITE,
)
def create_offer(
    product_id: UUID,
    data: OfferCreate,
    service: CatalogService = Depends(get_catalog_service),
):
    return LotOfferResponse.model_validate(service.create_offer(product_id, **data.model_dump()))


@router.patch(
    "/offers/{offer_id}",
    response_model=LotOfferResponse,
    operation_id="update_offer",
    summary="Editar una oferta (parcial)",
    description="Las solicitudes ya creadas conservan el precio y la presentación originales.",
    responses=error_responses(404),
    dependencies=_WRITE,
)
def update_offer(
    offer_id: UUID,
    data: OfferUpdate,
    service: CatalogService = Depends(get_catalog_service),
):
    return LotOfferResponse.model_validate(
        service.update_offer(offer_id, data.model_dump(exclude_unset=True))
    )


@router.delete(
    "/offers/{offer_id}",
    response_model=LotOfferResponse,
    operation_id="deactivate_offer",
    summary="Desactivar una oferta",
    description="No borra registros. Idempotente.",
    responses=error_responses(404),
    dependencies=_WRITE,
)
def deactivate_offer(
    offer_id: UUID,
    service: CatalogService = Depends(get_catalog_service),
):
    return LotOfferResponse.model_validate(service.deactivate_offer(offer_id))
