from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_supplier_service, require_permission
from app.modules.suppliers.schemas.supplier import (
    SupplierCreate,
    SupplierResponse,
    SupplierUpdate,
)
from app.modules.suppliers.services.supplier_service import SupplierService
from app.shared.schemas import error_responses
from app.shared.security import Permission

router = APIRouter(tags=["Proveedores"])

_READ = [Depends(require_permission(Permission.CATALOG_READ))]
_WRITE = [Depends(require_permission(Permission.CATALOG_WRITE))]


@router.post(
    "/suppliers",
    response_model=SupplierResponse,
    status_code=201,
    operation_id="create_supplier",
    summary="Registrar un proveedor",
    responses=error_responses(),
    dependencies=_WRITE,
)
def create_supplier(
    data: SupplierCreate,
    service: SupplierService = Depends(get_supplier_service),
):
    return SupplierResponse.model_validate(service.create_supplier(**data.model_dump()))


@router.get(
    "/suppliers",
    response_model=list[SupplierResponse],
    operation_id="list_suppliers",
    summary="Listar proveedores",
    description="Por defecto solo los activos; `include_inactive=true` incluye los desactivados.",
    responses=error_responses(),
    dependencies=_READ,
)
def list_suppliers(
    include_inactive: bool = False,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    service: SupplierService = Depends(get_supplier_service),
):
    suppliers = service.list_suppliers(include_inactive=include_inactive, limit=limit, offset=offset)

    return [SupplierResponse.model_validate(s) for s in suppliers]


@router.get(
    "/suppliers/{supplier_id}",
    response_model=SupplierResponse,
    operation_id="get_supplier",
    summary="Consultar un proveedor",
    responses=error_responses(404),
    dependencies=_READ,
)
def get_supplier(
    supplier_id: UUID,
    service: SupplierService = Depends(get_supplier_service),
):
    return SupplierResponse.model_validate(service.get_supplier(supplier_id))


@router.patch(
    "/suppliers/{supplier_id}",
    response_model=SupplierResponse,
    operation_id="update_supplier",
    summary="Editar un proveedor (parcial)",
    responses=error_responses(404),
    dependencies=_WRITE,
)
def update_supplier(
    supplier_id: UUID,
    data: SupplierUpdate,
    service: SupplierService = Depends(get_supplier_service),
):
    return SupplierResponse.model_validate(
        service.update_supplier(supplier_id, data.model_dump(exclude_unset=True))
    )


@router.delete(
    "/suppliers/{supplier_id}",
    response_model=SupplierResponse,
    operation_id="deactivate_supplier",
    summary="Desactivar un proveedor",
    description="No borra: conserva el proveedor, su catálogo y el historial de solicitudes. Idempotente.",
    responses=error_responses(404),
    dependencies=_WRITE,
)
def deactivate_supplier(
    supplier_id: UUID,
    service: SupplierService = Depends(get_supplier_service),
):
    return SupplierResponse.model_validate(service.deactivate_supplier(supplier_id))
