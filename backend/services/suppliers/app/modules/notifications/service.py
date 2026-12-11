"""Arma el correo de una solicitud de compra y lo entrega al transporte.

Implementa `PurchaseOrderNotifier`. No sabe de SMTP (eso es `EmailSender`) ni
de reglas de negocio (eso es PurchaseRequests).
"""

import logging
from decimal import Decimal
from email.message import EmailMessage
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.modules.notifications.contracts import (
    PurchaseOrderLine,
    PurchaseOrderMessage,
    PurchaseOrderNotifier,
)
from app.modules.notifications.smtp import EmailSender
from app.shared.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).parent / "templates"
TEMPLATE_NAME = "purchase_order.html"


def format_money(amount: Decimal, currency: str) -> str:
    """CLP -> '$8.000'; otras monedas -> '1,234.50 USD'."""
    if currency == "CLP" and amount == amount.to_integral_value():
        return "$" + f"{int(amount):,}".replace(",", ".")

    return f"{amount:,.2f} {currency}"


class PurchaseOrderEmailNotifier(PurchaseOrderNotifier):
    def __init__(self, sender: EmailSender, mail_from: str) -> None:
        self._sender = sender
        self._mail_from = mail_from
        # Autoescape: nombres y direcciones de usuarios no pueden inyectar HTML.
        self._templates = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            autoescape=select_autoescape(["html"]),
            undefined=StrictUndefined,
        )

    def send_purchase_order(self, message: PurchaseOrderMessage) -> None:
        try:
            email = self.build_email(message)
        except ExternalServiceError:
            raise
        except Exception as exc:  # plantilla o cabeceras inválidas
            logger.exception("Could not build the email for purchase request %s", message.request_id)
            raise ExternalServiceError("Could not build the purchase request email") from exc

        self._sender.send(email)

        logger.info("Purchase request %s emailed to the supplier", message.request_id)

    def build_email(self, message: PurchaseOrderMessage) -> EmailMessage:
        email = EmailMessage()
        email["Subject"] = f"Solicitud de compra {message.request_id}"
        email["From"] = self._mail_from
        email["To"] = message.supplier_email
        # El proveedor responde al contacto de la solicitud, no al remitente técnico.
        email["Reply-To"] = message.contact_email
        # Message-ID estable por solicitud: si un reintento duplicara el envío, el
        # receptor puede reconocerlo como el mismo mensaje.
        domain = self._mail_from.rpartition("@")[2] or "localhost"
        email["Message-ID"] = f"<purchase-request-{message.request_id}@{domain}>"

        view = self._view(message)
        # quoted-printable: el transporte queda en ASCII puro (tildes incluidas) y
        # no depende de que el servidor anuncie 8BITMIME.
        email.set_content(self._render_text(view), cte="quoted-printable")
        email.add_alternative(
            self._templates.get_template(TEMPLATE_NAME).render(**view),
            subtype="html",
            cte="quoted-printable",
        )

        return email

    # ----------------------------------------------------------------- helpers

    @staticmethod
    def _view(message: PurchaseOrderMessage) -> dict:
        def line_view(line: PurchaseOrderLine) -> dict:
            return {
                "product_name": line.product_name,
                "presentation": line.presentation,
                "number_of_lots": line.number_of_lots,
                "unit_price": format_money(line.unit_price, message.currency),
                "subtotal": format_money(line.subtotal, message.currency),
            }

        return {
            "request_id": str(message.request_id),
            "supplier_name": message.supplier_name,
            "lines": [line_view(line) for line in message.lines],
            "total_price": format_money(message.total_price, message.currency),
            "delivery_address": message.delivery_address,
            "contact_email": message.contact_email,
        }

    @staticmethod
    def _render_text(view: dict) -> str:
        lines = [
            f"Solicitud de compra {view['request_id']}",
            f"Proveedor: {view['supplier_name']}",
            "",
            "Productos solicitados:",
        ]

        for line in view["lines"]:
            lines.append(
                f"- {line['product_name']}: {line['number_of_lots']} lote(s) de "
                f"{line['presentation']} a {line['unit_price']} c/u "
                f"(subtotal {line['subtotal']})"
            )

        lines += [
            "",
            f"Total: {view['total_price']}",
            f"Dirección de entrega: {view['delivery_address']}",
            f"Contacto: {view['contact_email']}",
            "",
            "Este correo es una solicitud; no constituye una compra confirmada hasta "
            "que usted la confirme.",
        ]

        return "\n".join(lines)
