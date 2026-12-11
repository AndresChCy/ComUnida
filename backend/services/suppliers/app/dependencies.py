"""Dependencias de FastAPI: sesión, servicios y autenticación/autorización.

El cableado de servicios NO se hace aquí sino en `app/composition.py`, que
también usa gRPC; así ambas interfaces ejecutan la misma lógica.
"""

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.composition import Services, build_services, get_notifier, get_token_verifier
from app.modules.catalog.services.catalog_service import CatalogService
from app.modules.notifications.public import PurchaseOrderNotifier
from app.modules.purchase_requests.services.purchase_request_service import (
    PurchaseRequestService,
)
from app.modules.suppliers.services.supplier_service import SupplierService
from app.shared.database import get_db
from app.shared.exceptions import AuthenticationError
from app.shared.security import Permission, Principal, TokenVerifier

# auto_error=False: la falta de token la reportamos nosotros como 401 con el
# mismo formato de error que el resto de la API.
_bearer = HTTPBearer(auto_error=False, description="JWT emitido por el servicio de identidad")


def notifier_dependency() -> PurchaseOrderNotifier:
    return get_notifier()


def verifier_dependency() -> TokenVerifier:
    return get_token_verifier()


def get_services(
    db: Session = Depends(get_db),
    notifier: PurchaseOrderNotifier = Depends(notifier_dependency),
) -> Services:
    return build_services(db, notifier)


def get_supplier_service(services: Services = Depends(get_services)) -> SupplierService:
    return services.suppliers


def get_catalog_service(services: Services = Depends(get_services)) -> CatalogService:
    return services.catalog


def get_purchase_request_service(services: Services = Depends(get_services)) -> PurchaseRequestService:
    return services.purchases


# ------------------------------------------------------------------ seguridad

def get_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    verifier: TokenVerifier = Depends(verifier_dependency),
) -> Principal:
    """Valida el JWT. No se confía en el frontend ni en estar tras un gateway."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing bearer token")

    return verifier.verify(credentials.credentials)


def require_permission(permission: Permission) -> Callable[..., Principal]:
    """Dependencia que exige un permiso concreto (autorización por operación).

    Se usa en cada ruta: `dependencies=[Depends(require_permission(...))]`.
    Se evalúa antes de crear la sesión de base de datos.
    """

    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        principal.require(permission)

        return principal

    return dependency
