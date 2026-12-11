"""Punto central de composición de dependencias.

Es el único lugar que construye repositorios, servicios, interfaces públicas y
clientes de otros microservicios, y los conecta entre sí. Ningún servicio
instancia piezas de otro módulo ni de otro servicio.
"""

from functools import lru_cache
from uuid import UUID

from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.catalog.services.catalog_service import CatalogService
from app.modules.communities.public import CommunitiesPublic
from app.modules.orders.repositories.order_repository import OrderRepository
from app.modules.orders.services.order_service import OrderService
from app.shared.config import get_settings
from app.shared.database import get_db
from app.shared.suppliers_client import RemoteSuppliersClient, SuppliersClient
from app.shared.users_client import DemoUsersClient, RemoteUsersClient, UsersClient


# --- Users (microservicio externo) -------------------------------------------
# Un único cliente por proceso: así reutiliza conexiones y el token de servicio.
# En pruebas se sustituye por un mock.

@lru_cache
def get_remote_users_client() -> RemoteUsersClient:
    settings = get_settings()
    return RemoteUsersClient(
        settings.users_service_url,
        settings.users_client_id,
        settings.users_secret(),
        timeout=settings.users_timeout_seconds,
    )


def get_users_client() -> UsersClient:
    settings = get_settings()
    if settings.demo_users:
        return DemoUsersClient({
            UUID(settings.demo_admin_user_id),
            UUID(settings.demo_member_user_id),
        })
    return get_remote_users_client()


# --- Suppliers (microservicio externo, por gRPC) ------------------------------
# Un único cliente por proceso: reutiliza el canal gRPC entre peticiones. En
# pruebas se sustituye por un mock en memoria (override de `get_suppliers_client`).

@lru_cache
def _remote_suppliers_client() -> RemoteSuppliersClient:
    return RemoteSuppliersClient(get_settings())


def get_suppliers_client() -> SuppliersClient:
    return _remote_suppliers_client()


# --- Communities ------------------------------------------------------------
# El módulo conserva su estilo original (funciones que reciben `db`), por eso
# su interfaz pública se construye directamente con la sesión.

def get_communities_public(db: Session = Depends(get_db)) -> CommunitiesPublic:
    return CommunitiesPublic(db)


# --- Orders -----------------------------------------------------------------

def get_order_repository(db: Session = Depends(get_db)) -> OrderRepository:
    return OrderRepository(db)


def get_order_service(
    repository: OrderRepository = Depends(get_order_repository),
    users: UsersClient = Depends(get_users_client),
    communities: CommunitiesPublic = Depends(get_communities_public),
    suppliers: SuppliersClient = Depends(get_suppliers_client),
) -> OrderService:
    settings = get_settings()

    return OrderService(
        repository,
        users,
        communities,
        suppliers,
        validate_products=settings.suppliers_validate_products,
        shipping_rate_bps=settings.shipping_rate_bps,
        reservation_minutes=settings.reservation_minutes,
        payment_hold_minutes=settings.payment_hold_minutes,
    )


# --- Catalog (fachada de solo lectura del catálogo de Suppliers) -------------

def get_catalog_service(
    suppliers: SuppliersClient = Depends(get_suppliers_client),
) -> CatalogService:
    return CatalogService(suppliers)
