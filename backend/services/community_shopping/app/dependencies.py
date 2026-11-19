"""Punto central de composición de dependencias.

Es el único lugar que construye repositorios, servicios, interfaces públicas y
clientes de otros microservicios, y los conecta entre sí. Ningún servicio
instancia piezas de otro módulo ni de otro servicio.
"""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.communities.public import CommunitiesPublic
from app.modules.orders.repositories.order_repository import OrderRepository
from app.modules.orders.services.order_service import OrderService
from uuid import UUID

from app.shared.config import get_settings
from app.shared.database import get_db
from app.shared.users_client import DemoUsersClient, RemoteUsersClient, UsersClient


# --- Users (microservicio externo) -------------------------------------------
# Cliente real pendiente de implementar; en pruebas se sustituye por un mock.

def get_users_client() -> UsersClient:
    settings = get_settings()
    if settings.demo_users:
        return DemoUsersClient({
            UUID(settings.demo_admin_user_id),
            UUID(settings.demo_member_user_id),
        })
    return RemoteUsersClient()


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
) -> OrderService:
    return OrderService(repository, users, communities)
