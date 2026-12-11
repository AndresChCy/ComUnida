"""Contrato del envío de solicitudes de compra a proveedores.

Vive en un archivo sin dependencias para que el servicio de este módulo y
`public.py` puedan importarlo sin ciclos. Otros módulos lo obtienen desde
`public.py`.

El negocio (PurchaseRequests) depende solo de `PurchaseOrderNotifier`. Hoy lo
implementa un correo SMTP (Mailpit en desarrollo); reemplazarlo por una
integración real (API del proveedor, otro proveedor de correo) no toca la
lógica de negocio.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol, runtime_checkable
from uuid import UUID


def _plain(value: Decimal) -> str:
    """1.000 -> '1'; 0.500 -> '0.5' (sin notación científica)."""
    return format(value.normalize(), "f")


@dataclass(frozen=True)
class PurchaseOrderLine:
    """Una línea con los datos comerciales *originales* de la solicitud (snapshot)."""

    product_name: str
    lot_quantity: int
    unit_of_measure: str
    unit_content: Decimal | None
    content_unit: str | None
    number_of_lots: int
    unit_price: Decimal      # precio de UN lote
    subtotal: Decimal

    @property
    def presentation(self) -> str:
        """Presentación del lote, p. ej. '10 bolsa de 1 kg'."""
        text = f"{self.lot_quantity} {self.unit_of_measure}"

        if self.unit_content is not None and self.content_unit:
            text += f" de {_plain(self.unit_content)} {self.content_unit}"

        return text


@dataclass(frozen=True)
class PurchaseOrderMessage:
    request_id: UUID
    supplier_name: str
    supplier_email: str          # destinatario
    delivery_address: str
    contact_email: str           # a quién responde el proveedor
    currency: str
    total_price: Decimal
    lines: tuple[PurchaseOrderLine, ...]


@runtime_checkable
class PurchaseOrderNotifier(Protocol):
    def send_purchase_order(self, message: PurchaseOrderMessage) -> None:
        """Envía la solicitud al proveedor.

        Lanza `ExternalServiceError` si no se pudo enviar. Un envío exitoso NO
        significa que el proveedor haya aceptado la compra.
        """
        ...
