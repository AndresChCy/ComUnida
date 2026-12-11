import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from app.modules.catalog.public import CatalogPublic, PurchasableOffer
from app.modules.notifications.public import (
    PurchaseOrderLine,
    PurchaseOrderMessage,
    PurchaseOrderNotifier,
)
from app.modules.purchase_requests.models.purchase_request import (
    ALLOWED_TRANSITIONS,
    SENDABLE_STATUSES,
    SYSTEM_MANAGED_STATUSES,
    PurchaseRequest,
    PurchaseRequestStatus,
)
from app.modules.purchase_requests.models.purchase_request_item import PurchaseRequestItem
from app.modules.purchase_requests.repositories.purchase_request_repository import (
    PurchaseRequestRepository,
)
from app.modules.suppliers.public import SuppliersPublic, SupplierSummary
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
)
from app.shared.validation import (
    MAX_MONEY,
    MONEY_QUANTUM,
    clean_email,
    clean_text,
    page_bounds,
    parse_enum,
    parse_positive_int,
    parse_uuid,
)

logger = logging.getLogger(__name__)

MAX_ITEMS = 100
MAX_LOTS_PER_ITEM = 100_000


@dataclass(frozen=True)
class PurchaseItemInput:
    """Lo único que el cliente decide de una línea: qué oferta y cuántos lotes.

    No hay campo de precio a propósito: el precio y la presentación siempre se
    leen de la oferta almacenada.
    """

    lot_offer_id: UUID | str
    number_of_lots: int


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PurchaseRequestService:
    def __init__(
        self,
        repository: PurchaseRequestRepository,
        suppliers: SuppliersPublic,
        catalog: CatalogPublic,
        notifier: PurchaseOrderNotifier,
    ) -> None:
        self._repository = repository
        self._suppliers = suppliers
        self._catalog = catalog
        self._notifier = notifier

    # ---------------------------------------------------------------- creation

    def create_purchase_request(
        self,
        *,
        supplier_id: UUID,
        delivery_address: str,
        contact_email: str,
        items: Sequence[PurchaseItemInput],
        source_order_id: UUID | str | None = None,
    ) -> PurchaseRequest:
        address = clean_text(delivery_address, "delivery_address", max_length=300)
        email = clean_email(contact_email, "contact_email")
        source_order = None if source_order_id is None else parse_uuid(source_order_id, "source_order_id")
        wanted = self._validate_items(items)

        # Reglas 2 y 12: un solo proveedor, existente y activo.
        supplier = self._suppliers.get_summary(supplier_id)

        if supplier is None:
            raise NotFoundError("Supplier not found")

        if not supplier.is_active:
            raise ConflictError("Supplier is not active")

        offers = self._load_offers(supplier_id, wanted)

        currencies = {offer.currency for offer in offers.values()}

        if len(currencies) > 1:
            raise BusinessRuleViolation("All lot offers of a purchase request must use the same currency")

        # Reglas 7 y 8: el precio sale de lo almacenado; nunca del cliente.
        lines = []

        for offer_id, number_of_lots in wanted:
            offer = offers[offer_id]
            lines.append(
                PurchaseRequestItem(
                    lot_offer_id=offer.id,
                    product_name=offer.product_name,
                    lot_quantity=offer.lot_quantity,
                    unit_of_measure=offer.unit_of_measure,
                    unit_content=offer.unit_content,
                    content_unit=offer.content_unit,
                    number_of_lots=number_of_lots,
                    unit_price=offer.total_price,
                    subtotal=(offer.total_price * number_of_lots).quantize(MONEY_QUANTUM),
                )
            )

        # total_price = SUM(number_of_lots * unit_price), todo en Decimal.
        total = sum((line.subtotal for line in lines), Decimal("0.00")).quantize(MONEY_QUANTUM)

        if total > MAX_MONEY:
            raise BusinessRuleViolation("The total price of the purchase request is too large")

        request = PurchaseRequest(
            supplier_id=supplier_id,
            source_order_id=source_order,
            delivery_address=address,
            contact_email=email,
            status=PurchaseRequestStatus.DRAFT,
            total_price=total,
            currency=currencies.pop(),
            items=lines,
        )

        # Regla 9: la solicitud y sus líneas se guardan en una sola transacción.
        return self._repository.add(request)

    # ----------------------------------------------------------------- queries

    def get_purchase_request(self, request_id: UUID) -> PurchaseRequest:
        request = self._repository.get_by_id(request_id)

        if request is None:
            raise NotFoundError("Purchase request not found")

        return request

    def list_purchase_requests(
        self,
        *,
        supplier_id: UUID | None = None,
        status: PurchaseRequestStatus | str | None = None,
        source_order_id: UUID | str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[PurchaseRequest]:
        limit, offset = page_bounds(limit, offset)

        return self._repository.list_requests(
            supplier_id=supplier_id,
            status=None if status is None else parse_enum(PurchaseRequestStatus, status, "status"),
            source_order_id=None if source_order_id is None else parse_uuid(source_order_id, "source_order_id"),
            limit=limit,
            offset=offset,
        )

    # ------------------------------------------------------------------ status

    def update_status(self, request_id: UUID, new_status: PurchaseRequestStatus | str) -> PurchaseRequest:
        target = parse_enum(PurchaseRequestStatus, new_status, "status")

        if target in SYSTEM_MANAGED_STATUSES:
            raise ConflictError(
                f"Status {target} is only set by the send operation"
            )

        request = self._lock(request_id)
        self._transition(request, target)

        return self._repository.save(request)

    def send_purchase_request(self, request_id: UUID) -> PurchaseRequest:
        """Envía la solicitud al proveedor por correo. Seguro ante reintentos.

        * Con la fila bloqueada, dos envíos simultáneos se serializan: el
          segundo ve `SENT` y no vuelve a enviar.
        * Si ya está `SENT`, devuelve la solicitud tal cual (idempotente).
        * Si el envío falla queda `FAILED` (con el motivo) y puede reintentarse.
        * `SENT` solo significa que el correo salió, no que el proveedor acepte.
        """
        request = self._lock(request_id)

        if request.status == PurchaseRequestStatus.SENT:
            logger.info("Purchase request %s was already sent; not sending again", request.id)
            return request

        if request.status not in SENDABLE_STATUSES:
            raise ConflictError(f"Cannot send a purchase request in status {request.status}")

        supplier = self._suppliers.get_summary(request.supplier_id)

        if supplier is None or not supplier.is_active:
            raise ConflictError("Supplier is not active")

        message = self._build_message(request, supplier)

        if request.status != PurchaseRequestStatus.PENDING_SEND:
            self._transition(request, PurchaseRequestStatus.PENDING_SEND)

        try:
            self._notifier.send_purchase_order(message)
        except Exception as exc:
            # Cualquier fallo del envío (SMTP caído, plantilla rota...) deja la
            # solicitud FAILED y reintentable; el detalle queda en el log.
            logger.error("Sending purchase request %s failed", request.id, exc_info=True)
            root = exc.__cause__ or exc
            self._transition(request, PurchaseRequestStatus.FAILED)
            request.last_error = f"Email delivery failed: {type(root).__name__}"
            self._repository.save(request)

            if isinstance(exc, ExternalServiceError):
                raise

            raise ExternalServiceError("Could not send the purchase request email") from exc

        self._transition(request, PurchaseRequestStatus.SENT)
        request.sent_at = _now()
        request.last_error = None

        return self._repository.save(request)

    # ----------------------------------------------------------------- helpers

    def _lock(self, request_id: UUID) -> PurchaseRequest:
        request = self._repository.get_for_update(request_id)

        if request is None:
            raise NotFoundError("Purchase request not found")

        return request

    @staticmethod
    def _transition(request: PurchaseRequest, target: PurchaseRequestStatus) -> None:
        if target not in ALLOWED_TRANSITIONS[request.status]:
            raise ConflictError(
                f"Cannot change purchase request status from {request.status} to {target}"
            )

        request.status = target

    @staticmethod
    def _validate_items(items: Sequence[PurchaseItemInput]) -> list[tuple[UUID, int]]:
        if not items:
            raise BusinessRuleViolation("A purchase request needs at least one item")

        if len(items) > MAX_ITEMS:
            raise BusinessRuleViolation(f"A purchase request can have at most {MAX_ITEMS} items")

        wanted: list[tuple[UUID, int]] = []
        seen: set[UUID] = set()

        for item in items:
            offer_id = parse_uuid(item.lot_offer_id, "lot_offer_id")
            # Regla 5: lotes > 0 (y enteros: un lote no se fracciona).
            lots = parse_positive_int(item.number_of_lots, "number_of_lots", maximum=MAX_LOTS_PER_ITEM)

            if offer_id in seen:
                raise BusinessRuleViolation("A lot offer can only appear once in a purchase request")

            seen.add(offer_id)
            wanted.append((offer_id, lots))

        return wanted

    def _load_offers(
        self,
        supplier_id: UUID,
        wanted: list[tuple[UUID, int]],
    ) -> dict[UUID, PurchasableOffer]:
        offers = {
            offer.id: offer
            for offer in self._catalog.get_purchasable_offers([offer_id for offer_id, _ in wanted])
        }

        # Regla 1/3/4: existen, son del proveedor indicado y están activas.
        missing = [str(offer_id) for offer_id, _ in wanted if offer_id not in offers]

        if missing:
            raise NotFoundError(f"Lot offer not found: {', '.join(missing)}")

        if any(offer.supplier_id != supplier_id for offer in offers.values()):
            raise BusinessRuleViolation(
                "All lot offers of a purchase request must belong to the supplier of the request"
            )

        inactive = [str(offer.id) for offer in offers.values() if not offer.is_active]

        if inactive:
            raise ConflictError(f"Lot offer is not active: {', '.join(inactive)}")

        return offers

    @staticmethod
    def _build_message(request: PurchaseRequest, supplier: SupplierSummary) -> PurchaseOrderMessage:
        return PurchaseOrderMessage(
            request_id=request.id,
            supplier_name=supplier.name,
            supplier_email=supplier.email,
            delivery_address=request.delivery_address,
            contact_email=request.contact_email,
            currency=request.currency,
            total_price=request.total_price,
            lines=tuple(
                PurchaseOrderLine(
                    product_name=item.product_name,
                    lot_quantity=item.lot_quantity,
                    unit_of_measure=item.unit_of_measure,
                    unit_content=item.unit_content,
                    content_unit=item.content_unit,
                    number_of_lots=item.number_of_lots,
                    unit_price=item.unit_price,
                    subtotal=item.subtotal,
                )
                for item in request.items
            ),
        )
