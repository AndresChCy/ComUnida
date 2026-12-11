"""Raíz de composición: el ÚNICO lugar que construye repositorios y servicios.

REST (`app/dependencies.py`) y gRPC (`app/grpc_server/runtime.py`) llaman a
`build_services`, así que ambas interfaces ejecutan exactamente la misma lógica
de negocio con el mismo cableado. Este módulo no conoce FastAPI ni gRPC.
"""

from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy.orm import Session

from app.modules.catalog.public import CatalogPublic
from app.modules.catalog.repositories.catalog_repository import CatalogRepository
from app.modules.catalog.services.catalog_service import CatalogService
from app.modules.notifications.public import PurchaseOrderNotifier
from app.modules.notifications.service import PurchaseOrderEmailNotifier
from app.modules.notifications.smtp import SmtpEmailSender
from app.modules.purchase_requests.repositories.purchase_request_repository import (
    PurchaseRequestRepository,
)
from app.modules.purchase_requests.services.purchase_request_service import (
    PurchaseRequestService,
)
from app.modules.suppliers.public import SuppliersPublic
from app.modules.suppliers.repositories.supplier_repository import SupplierRepository
from app.modules.suppliers.services.supplier_service import SupplierService
from app.shared.config import get_settings
from app.shared.security import TokenVerifier


@dataclass(frozen=True)
class Services:
    suppliers: SupplierService
    catalog: CatalogService
    purchases: PurchaseRequestService


def build_services(db: Session, notifier: PurchaseOrderNotifier) -> Services:
    """Conecta repositorios y servicios sobre una sesión de base de datos.

    Los módulos solo se conocen a través de sus `public.py`.
    """
    suppliers = SupplierService(SupplierRepository(db))
    suppliers_public = SuppliersPublic(suppliers)

    catalog = CatalogService(CatalogRepository(db), suppliers_public)
    catalog_public = CatalogPublic(catalog)

    purchases = PurchaseRequestService(
        PurchaseRequestRepository(db),
        suppliers_public,
        catalog_public,
        notifier,
    )

    return Services(suppliers=suppliers, catalog=catalog, purchases=purchases)


@lru_cache
def get_notifier() -> PurchaseOrderNotifier:
    """Notificador de producción: correo por SMTP (Mailpit en desarrollo).

    Para integrar a un proveedor real basta devolver otra implementación de
    `PurchaseOrderNotifier`; el negocio no cambia.
    """
    settings = get_settings()

    return PurchaseOrderEmailNotifier(
        SmtpEmailSender(
            settings.smtp_host,
            settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            starttls=settings.smtp_starttls,
            use_ssl=settings.smtp_use_ssl,
            timeout=settings.smtp_timeout,
        ),
        settings.mail_from,
    )


@lru_cache
def get_token_verifier() -> TokenVerifier:
    """Verificador JWT compartido por REST y gRPC. Falla si falta la clave."""
    settings = get_settings()

    if not settings.jwt_verification_key:
        raise RuntimeError(
            "JWT_VERIFICATION_KEY is not set: refusing to run without authentication"
        )

    return TokenVerifier(
        settings.jwt_verification_key,
        algorithm=settings.jwt_algorithm,
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        leeway_seconds=settings.jwt_leeway_seconds,
    )
