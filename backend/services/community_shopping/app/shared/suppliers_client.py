"""Puerto hacia el microservicio Suppliers (proveedores, catálogo y compras).

Suppliers es un servicio independiente (otra base de datos). Aquí NO existen sus
tablas ni claves foráneas hacia ellas: los ids de productos, ofertas y
solicitudes de compra son UUID simples —referencias lógicas— y se consultan a
través de este contrato por gRPC (la interfaz entre microservicios de Suppliers).

`SuppliersClient` es lo que consumen Orders y Catalog. `RemoteSuppliersClient`
es la implementación real; en pruebas se sustituye por un mock en memoria.

El contrato `.proto` (`app/proto/suppliers.proto`) lo define y versiona Suppliers;
esta es una copia que `tests/test_suppliers_contract.py` compara con el original.
"""

import logging
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

import grpc

from app.shared.config import Settings, get_settings
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    PendingFeatureError,
)
from app.shared.service_auth import ServiceTokenProvider

logger = logging.getLogger(__name__)

# Permisos que este servicio solicita a Suppliers (mínimo privilegio: NUNCA
# `catalog:write`; el catálogo lo administran otras personas/servicios).
SUPPLIERS_SCOPES = ("catalog:read", "purchases:read", "purchases:write", "purchases:send")

# Una solicitud en estos estados cuenta como "vigente" para su pedido: no se
# crea otra al mismo proveedor. CANCELLED y REJECTED liberan el pedido.
ACTIVE_PURCHASE_STATUSES = frozenset({"DRAFT", "PENDING_SEND", "SENT", "CONFIRMED", "FAILED"})

_STATUS_PREFIX = "PURCHASE_REQUEST_STATUS_"
_UNAVAILABLE = "The suppliers service is not available"


# ----------------------------------------------------------------------- DTOs

@dataclass(frozen=True)
class CatalogOffer:
    """Presentación comercial (lote) de un producto, con su precio."""

    id: UUID
    quantity: int                      # unidades que contiene el lote
    unit_of_measure: str               # bolsa, botella, caja...
    unit_content: Decimal | None       # contenido de cada unidad (1 kg...)
    content_unit: str | None
    total_price: Decimal               # precio de TODO el lote
    currency: str


@dataclass(frozen=True)
class CatalogSupplier:
    id: UUID
    name: str


@dataclass(frozen=True)
class CatalogProduct:
    id: UUID
    supplier: CatalogSupplier
    name: str
    description: str | None
    category: str | None
    brand: str | None
    offers: list[CatalogOffer] = field(default_factory=list)

    @property
    def supplier_id(self) -> UUID:
        return self.supplier.id


@dataclass(frozen=True)
class PurchaseItemInfo:
    lot_offer_id: UUID
    product_name: str
    lot_quantity: int
    unit_of_measure: str
    unit_content: Decimal | None
    content_unit: str | None
    number_of_lots: int
    unit_price: Decimal
    subtotal: Decimal


@dataclass(frozen=True)
class PurchaseRequestInfo:
    id: UUID
    supplier_id: UUID
    source_order_id: UUID | None
    delivery_address: str
    contact_email: str
    status: str                        # DRAFT, PENDING_SEND, SENT, CONFIRMED, REJECTED, CANCELLED, FAILED
    total_price: Decimal
    currency: str
    items: list[PurchaseItemInfo]
    sent_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


# --------------------------------------------------------------------- puerto

@runtime_checkable
class SuppliersClient(Protocol):
    def get_product(self, product_id: UUID) -> CatalogProduct | None:
        """El producto comprable (activo, de un proveedor activo) con sus ofertas
        activas, o None si no existe o no está disponible."""
        ...

    def list_catalog(
        self,
        *,
        supplier_id: UUID | None = None,
        category: str | None = None,
        name: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[CatalogProduct]:
        """Catálogo unificado de lo comprable."""
        ...

    def create_purchase_request(
        self,
        *,
        supplier_id: UUID,
        source_order_id: UUID,
        delivery_address: str,
        contact_email: str,
        items: Sequence[tuple[UUID, int]],
    ) -> PurchaseRequestInfo:
        """Crea una solicitud (estado DRAFT). `items` = (id de oferta, número de lotes);
        el precio y el total los calcula Suppliers."""
        ...

    def list_purchase_requests(self, *, source_order_id: UUID) -> list[PurchaseRequestInfo]:
        ...

    def get_purchase_request(self, request_id: UUID) -> PurchaseRequestInfo:
        """NotFoundError si no existe."""
        ...

    def send_purchase_request(self, request_id: UUID) -> PurchaseRequestInfo:
        """Envía la solicitud al proveedor. Seguro ante reintentos (idempotente)."""
        ...


# ------------------------------------------------------------ implementación gRPC

def _decimal(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _optional(message: Any, name: str) -> Any:
    return getattr(message, name) if message.HasField(name) else None


def _utc(timestamp: Any) -> datetime:
    # Los timestamps de Suppliers son UTC; `ToDatetime()` los devuelve sin zona.
    return timestamp.ToDatetime().replace(tzinfo=timezone.utc)


def _offer(message: Any) -> CatalogOffer:
    return CatalogOffer(
        id=UUID(message.id),
        quantity=message.quantity,
        unit_of_measure=message.unit_of_measure,
        unit_content=_decimal(_optional(message, "unit_content")),
        content_unit=_optional(message, "content_unit"),
        total_price=Decimal(message.total_price),
        currency=message.currency,
    )


def _product(message: Any) -> CatalogProduct:
    return CatalogProduct(
        id=UUID(message.id),
        supplier=CatalogSupplier(id=UUID(message.supplier.id), name=message.supplier.name),
        name=message.name,
        description=_optional(message, "description"),
        category=_optional(message, "category"),
        brand=_optional(message, "brand"),
        offers=[_offer(offer) for offer in message.offers],
    )


def _purchase(pb: Any, message: Any) -> PurchaseRequestInfo:
    source_order_id = _optional(message, "source_order_id")

    return PurchaseRequestInfo(
        id=UUID(message.id),
        supplier_id=UUID(message.supplier_id),
        source_order_id=None if source_order_id is None else UUID(source_order_id),
        delivery_address=message.delivery_address,
        contact_email=message.contact_email,
        status=pb.PurchaseRequestStatus.Name(message.status).removeprefix(_STATUS_PREFIX),
        total_price=Decimal(message.total_price),
        currency=message.currency,
        items=[
            PurchaseItemInfo(
                lot_offer_id=UUID(item.lot_offer_id),
                product_name=item.product_name,
                lot_quantity=item.lot_quantity,
                unit_of_measure=item.unit_of_measure,
                unit_content=_decimal(_optional(item, "unit_content")),
                content_unit=_optional(item, "content_unit"),
                number_of_lots=item.number_of_lots,
                unit_price=Decimal(item.unit_price),
                subtotal=Decimal(item.subtotal),
            )
            for item in message.items
        ],
        sent_at=_utc(message.sent_at) if message.HasField("sent_at") else None,
        last_error=_optional(message, "last_error"),
        created_at=_utc(message.created_at),
        updated_at=_utc(message.updated_at),
    )


def _translate(error: grpc.RpcError, unavailable_message: str) -> Exception:
    """Estado gRPC de Suppliers -> error de dominio de este servicio."""
    code, details = error.code(), (error.details() or "")

    if code == grpc.StatusCode.NOT_FOUND:
        return NotFoundError(details or "Not found")

    if code == grpc.StatusCode.INVALID_ARGUMENT:
        return BusinessRuleViolation(details or "Invalid data")

    if code == grpc.StatusCode.FAILED_PRECONDITION:
        return ConflictError(details or "Conflict")

    if code in (grpc.StatusCode.UNAUTHENTICATED, grpc.StatusCode.PERMISSION_DENIED):
        # No es un error del usuario: este servicio está mal configurado
        # (secreto, audiencia o permisos). Se registra y se oculta el detalle.
        logger.error("Suppliers rejected this service's credentials (%s): %s", code.name, details)
        return ExternalServiceError(_UNAVAILABLE)

    logger.error("Suppliers call failed (%s): %s", code.name, details)
    return ExternalServiceError(unavailable_message)


class RemoteSuppliersClient:
    """Cliente gRPC real. Abre el canal y las credenciales en la PRIMERA llamada,
    así que construirlo no requiere red ni el código generado.

    Si falta la clave de firma (`SUPPLIERS_JWT_KEY`) toda operación responde 501
    (`PendingFeatureError`), igual que `RemoteUsersClient` mientras no exista Users.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        channel: Any = None,
        token_provider: ServiceTokenProvider | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._channel = channel
        self._tokens = token_provider
        self._lock = threading.Lock()
        self._pb: Any = None
        self._catalog: Any = None
        self._purchases: Any = None

    # ---------------------------------------------------------------- catálogo

    def get_product(self, product_id: UUID) -> CatalogProduct | None:
        pb = self._ready()

        try:
            response = self._call(
                self._catalog.GetProduct, pb.GetProductRequest(id=str(product_id))
            )
        except NotFoundError:
            return None

        return _product(response)

    def list_catalog(
        self,
        *,
        supplier_id: UUID | None = None,
        category: str | None = None,
        name: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[CatalogProduct]:
        pb = self._ready()
        fields: dict[str, Any] = {"limit": limit, "offset": offset}

        if supplier_id is not None:
            fields["supplier_id"] = str(supplier_id)
        if category is not None:
            fields["category"] = category
        if name is not None:
            fields["name"] = name

        response = self._call(self._catalog.ListCatalog, pb.ListCatalogRequest(**fields))

        return [_product(product) for product in response.products]

    # ------------------------------------------------------ solicitudes de compra

    def create_purchase_request(
        self,
        *,
        supplier_id: UUID,
        source_order_id: UUID,
        delivery_address: str,
        contact_email: str,
        items: Sequence[tuple[UUID, int]],
    ) -> PurchaseRequestInfo:
        pb = self._ready()
        request = pb.CreatePurchaseRequestRequest(
            supplier_id=str(supplier_id),
            source_order_id=str(source_order_id),
            delivery_address=delivery_address,
            contact_email=contact_email,
            items=[
                pb.PurchaseItemInput(lot_offer_id=str(offer_id), number_of_lots=lots)
                for offer_id, lots in items
            ],
        )

        return _purchase(pb, self._call(self._purchases.CreatePurchaseRequest, request))

    def list_purchase_requests(self, *, source_order_id: UUID) -> list[PurchaseRequestInfo]:
        pb = self._ready()
        response = self._call(
            self._purchases.ListPurchaseRequests,
            pb.ListPurchaseRequestsRequest(source_order_id=str(source_order_id), limit=500),
        )

        return [_purchase(pb, message) for message in response.purchase_requests]

    def get_purchase_request(self, request_id: UUID) -> PurchaseRequestInfo:
        pb = self._ready()

        return _purchase(
            pb,
            self._call(self._purchases.GetPurchaseRequest, pb.GetPurchaseRequestRequest(id=str(request_id))),
        )

    def send_purchase_request(self, request_id: UUID) -> PurchaseRequestInfo:
        pb = self._ready()
        response = self._call(
            self._purchases.SendPurchaseRequest,
            pb.SendPurchaseRequestRequest(id=str(request_id)),
            unavailable_message="Could not send the purchase request to the supplier; try again later",
        )

        return _purchase(pb, response)

    # ----------------------------------------------------------------- internals

    def _ready(self) -> Any:
        """Prepara credenciales, canal y stubs (una sola vez). Devuelve el módulo pb2."""
        if self._pb is not None:
            return self._pb

        with self._lock:
            if self._pb is None:
                settings = self._settings

                if self._tokens is None:
                    if not settings.suppliers_jwt_key:
                        raise PendingFeatureError(
                            "Integration with the Suppliers microservice is not configured "
                            "(set SUPPLIERS_JWT_KEY)"
                        )

                    self._tokens = ServiceTokenProvider(
                        key=settings.suppliers_jwt_key,
                        subject=settings.service_name,
                        scopes=SUPPLIERS_SCOPES,
                        algorithm=settings.suppliers_jwt_algorithm,
                        issuer=settings.suppliers_jwt_issuer,
                        audience=settings.suppliers_jwt_audience,
                        ttl_seconds=settings.suppliers_token_ttl_seconds,
                    )

                channel = self._channel or self._open_channel()

                from app.proto import suppliers_pb2 as pb
                from app.proto import suppliers_pb2_grpc as pb_grpc

                self._catalog = pb_grpc.CatalogServiceStub(channel)
                self._purchases = pb_grpc.PurchaseServiceStub(channel)
                self._pb = pb

        return self._pb

    def _open_channel(self) -> Any:
        settings = self._settings

        if not settings.suppliers_tls_ca_file:
            logger.warning(
                "Connecting to Suppliers (%s) WITHOUT TLS. Set SUPPLIERS_TLS_CA_FILE "
                "outside local development.",
                settings.suppliers_grpc_target,
            )
            return grpc.insecure_channel(settings.suppliers_grpc_target)

        def read(path: str | None) -> bytes | None:
            return Path(path).read_bytes() if path else None

        credentials = grpc.ssl_channel_credentials(
            root_certificates=read(settings.suppliers_tls_ca_file),
            private_key=read(settings.suppliers_tls_key_file),
            certificate_chain=read(settings.suppliers_tls_cert_file),
        )

        return grpc.secure_channel(settings.suppliers_grpc_target, credentials)

    def _call(self, method: Any, request: Any, *, unavailable_message: str = _UNAVAILABLE) -> Any:
        try:
            return method(
                request,
                timeout=self._settings.suppliers_timeout_seconds,
                # Token nuevo y de corta vida en cada llamada.
                metadata=(("authorization", f"Bearer {self._tokens.token()}"),),
            )
        except grpc.RpcError as error:
            raise _translate(error, unavailable_message) from error
