"""Conversión entre mensajes protobuf y el dominio.

No contiene reglas de negocio: solo traduce formatos. Los importes viajan como
texto decimal y nunca pasan por float.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from google.protobuf.timestamp_pb2 import Timestamp

from app.modules.purchase_requests.models import PurchaseRequestStatus
from app.proto import suppliers_pb2 as pb
from app.shared.exceptions import BusinessRuleViolation

_STATUS_PREFIX = "PURCHASE_REQUEST_STATUS_"


# --------------------------------------------------------------- formatos

def to_timestamp(value: datetime) -> Timestamp:
    if value.tzinfo is None:                       # SQLite devuelve fechas sin zona
        value = value.replace(tzinfo=timezone.utc)

    timestamp = Timestamp()
    timestamp.FromDatetime(value.astimezone(timezone.utc))

    return timestamp


def format_money(value: Decimal) -> str:
    return f"{value:.2f}"


def format_quantity(value: Decimal) -> str:
    return f"{value:.3f}"


def _present(**fields: Any) -> dict[str, Any]:
    """Descarta los None: un campo `optional` sin valor simplemente no se envía."""
    return {name: value for name, value in fields.items() if value is not None}


def optional_field(request: Any, name: str) -> Any:
    """Valor de un campo `optional` del request, o None si el cliente no lo envió."""
    return getattr(request, name) if request.HasField(name) else None


def present_fields(request: Any, names: tuple[str, ...]) -> dict[str, Any]:
    """Solo los campos `optional` enviados (actualización parcial / PATCH)."""
    return {name: getattr(request, name) for name in names if request.HasField(name)}


# --------------------------------------------------------------- estados

def status_to_pb(status: PurchaseRequestStatus) -> int:
    return pb.PurchaseRequestStatus.Value(f"{_STATUS_PREFIX}{status.value}")


def status_from_pb(number: int) -> PurchaseRequestStatus:
    try:
        name = pb.PurchaseRequestStatus.Name(number)
    except ValueError:
        raise BusinessRuleViolation("status is not a valid purchase request status") from None

    if name == f"{_STATUS_PREFIX}UNSPECIFIED":
        raise BusinessRuleViolation("status is required")

    return PurchaseRequestStatus(name.removeprefix(_STATUS_PREFIX))


# ------------------------------------------------------ dominio -> protobuf

def supplier_to_pb(supplier) -> pb.Supplier:
    return pb.Supplier(
        **_present(
            id=str(supplier.id),
            name=supplier.name,
            rut=supplier.rut,
            email=supplier.email,
            phone=supplier.phone,
            address=supplier.address,
            is_active=supplier.is_active,
        ),
        created_at=to_timestamp(supplier.created_at),
        updated_at=to_timestamp(supplier.updated_at),
    )


def offer_to_pb(offer) -> pb.LotOffer:
    return pb.LotOffer(
        **_present(
            id=str(offer.id),
            product_id=str(offer.product_id),
            quantity=offer.quantity,
            unit_of_measure=offer.unit_of_measure,
            unit_content=None if offer.unit_content is None else format_quantity(offer.unit_content),
            content_unit=offer.content_unit,
            total_price=format_money(offer.total_price),
            currency=offer.currency,
            is_active=offer.is_active,
        ),
        created_at=to_timestamp(offer.created_at),
        updated_at=to_timestamp(offer.updated_at),
    )


def product_to_pb(view) -> pb.CatalogProduct:
    return pb.CatalogProduct(
        **_present(
            id=str(view.id),
            name=view.name,
            description=view.description,
            category=view.category,
            brand=view.brand,
            is_active=view.is_active,
        ),
        supplier=pb.SupplierRef(
            id=str(view.supplier.id),
            name=view.supplier.name,
            is_active=view.supplier.is_active,
        ),
        offers=[offer_to_pb(offer) for offer in view.offers],
        created_at=to_timestamp(view.created_at),
        updated_at=to_timestamp(view.updated_at),
    )


def purchase_item_to_pb(item) -> pb.PurchaseRequestItem:
    return pb.PurchaseRequestItem(
        **_present(
            id=str(item.id),
            lot_offer_id=str(item.lot_offer_id),
            product_name=item.product_name,
            lot_quantity=item.lot_quantity,
            unit_of_measure=item.unit_of_measure,
            unit_content=None if item.unit_content is None else format_quantity(item.unit_content),
            content_unit=item.content_unit,
            number_of_lots=item.number_of_lots,
            unit_price=format_money(item.unit_price),
            subtotal=format_money(item.subtotal),
        )
    )


def purchase_request_to_pb(request) -> pb.PurchaseRequest:
    message = pb.PurchaseRequest(
        **_present(
            id=str(request.id),
            supplier_id=str(request.supplier_id),
            source_order_id=None if request.source_order_id is None else str(request.source_order_id),
            delivery_address=request.delivery_address,
            contact_email=request.contact_email,
            status=status_to_pb(request.status),
            total_price=format_money(request.total_price),
            currency=request.currency,
            last_error=request.last_error,
        ),
        items=[purchase_item_to_pb(item) for item in request.items],
        created_at=to_timestamp(request.created_at),
        updated_at=to_timestamp(request.updated_at),
    )

    if request.sent_at is not None:
        message.sent_at.CopyFrom(to_timestamp(request.sent_at))

    return message
