"""Intercambio SMTP REAL por socket (sin mocks) contra un servidor mínimo en un hilo.

Complementa a los tests con `smtplib` simulado: aquí `SmtpEmailSender` usa el
`smtplib` de verdad y se comprueban los bytes que llegan al servidor, igual que
los recibiría Mailpit. No necesita Docker ni red externa.
"""

import email as email_lib
import socketserver
import threading
from decimal import Decimal
from email import policy
from uuid import uuid4

import pytest

from app.modules.notifications.contracts import PurchaseOrderLine, PurchaseOrderMessage
from app.modules.notifications.service import PurchaseOrderEmailNotifier
from app.modules.notifications.smtp import SmtpEmailSender
from app.shared.exceptions import ExternalServiceError


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        server, buffer, in_data = self.server, [], False
        self.wfile.write(b"220 test ESMTP\r\n")

        for raw in self.rfile:
            line = raw.rstrip(b"\r\n")

            if in_data:
                if line == b".":
                    server.received.append({"from": server.sender, "to": server.recipients,
                                            "data": b"\r\n".join(buffer)})
                    buffer, in_data = [], False
                    self.wfile.write(b"250 OK queued\r\n")
                else:
                    buffer.append(line[1:] if line.startswith(b"..") else line)
                continue

            command = line.upper()

            if command.startswith((b"EHLO", b"HELO")):
                server.sender, server.recipients = None, []
                self.wfile.write(b"250 test\r\n")
            elif command.startswith(b"MAIL FROM:"):
                server.sender = line[10:].decode().strip().strip("<>").split(">")[0]
                self.wfile.write(b"250 OK\r\n")
            elif command.startswith(b"RCPT TO:"):
                server.recipients.append(line[8:].decode().strip().strip("<>").split(">")[0])
                self.wfile.write(b"250 OK\r\n")
            elif command == b"DATA":
                in_data = True
                self.wfile.write(b"354 end with <CRLF>.<CRLF>\r\n")
            elif command == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.wfile.write(b"250 OK\r\n")


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.received, self.sender, self.recipients = [], None, []


@pytest.fixture()
def smtp_server():
    server = _Server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    yield server

    server.shutdown()
    server.server_close()


def _message(**overrides):
    data = dict(
        request_id=uuid4(),
        supplier_name="Distribuidora Ñuble",
        supplier_email="ventas@nuble.cl",
        delivery_address="Av. Los Carrera 1234, Concepción",
        contact_email="compras@comunidad.cl",
        currency="CLP",
        total_price=Decimal("168000.00"),
        lines=(
            PurchaseOrderLine("Arroz grado 1", 10, "bolsa", Decimal("1.000"), "kg", 3,
                              Decimal("8000.00"), Decimal("24000.00")),
            PurchaseOrderLine("Aceite de maravilla", 12, "botella", Decimal("0.500"), "L", 2,
                              Decimal("72000.00"), Decimal("144000.00")),
        ),
    )
    data.update(overrides)

    return PurchaseOrderMessage(**data)


def _notifier(server):
    return PurchaseOrderEmailNotifier(
        SmtpEmailSender("127.0.0.1", server.server_address[1], timeout=5),
        "compras@community-shopping.local",
    )


def test_the_email_arrives_over_real_smtp_with_envelope_and_headers(smtp_server):
    message = _message()

    _notifier(smtp_server).send_purchase_order(message)

    assert len(smtp_server.received) == 1
    delivered = smtp_server.received[0]
    assert delivered["from"] == "compras@community-shopping.local"
    assert delivered["to"] == ["ventas@nuble.cl"]

    parsed = email_lib.message_from_bytes(delivered["data"], policy=policy.default)
    assert parsed["Subject"] == f"Solicitud de compra {message.request_id}"
    assert parsed["Reply-To"] == "compras@comunidad.cl"
    assert parsed["Message-ID"] == f"<purchase-request-{message.request_id}@community-shopping.local>"
    assert parsed.get_content_type() == "multipart/alternative"


def test_transport_is_pure_ascii_and_accents_survive(smtp_server):
    _notifier(smtp_server).send_purchase_order(_message())

    raw = smtp_server.received[0]["data"]
    raw.decode("ascii")                                    # no hay bytes de 8 bits en el cable

    parsed = email_lib.message_from_bytes(raw, policy=policy.default)
    html = parsed.get_body(preferencelist=("html",)).get_content()
    text = parsed.get_body(preferencelist=("plain",)).get_content()
    for body in (html, text):
        assert "Concepción" in body and "Distribuidora Ñuble" in body
        assert "$168.000" in body and "Arroz grado 1" in body


def test_all_required_fields_are_in_the_delivered_html(smtp_server):
    message = _message()

    _notifier(smtp_server).send_purchase_order(message)

    parsed = email_lib.message_from_bytes(smtp_server.received[0]["data"], policy=policy.default)
    html = parsed.get_body(preferencelist=("html",)).get_content()
    for expected in [str(message.request_id), "Distribuidora Ñuble", "Arroz grado 1", "10 bolsa de 1 kg",
                     "12 botella de 0.5 L", "$8.000", "$24.000", "$72.000", "$144.000", "$168.000",
                     "Av. Los Carrera 1234, Concepción", "compras@comunidad.cl"]:
        assert expected in html, expected


def test_a_closed_port_becomes_a_domain_error():
    server = _Server()
    port = server.server_address[1]
    server.server_close()                                   # nadie escucha en ese puerto

    notifier = PurchaseOrderEmailNotifier(SmtpEmailSender("127.0.0.1", port, timeout=2), "compras@x.cl")

    with pytest.raises(ExternalServiceError) as raised:
        notifier.send_purchase_order(_message())

    assert isinstance(raised.value.__cause__, OSError)


# ----------------------------------------- flujo completo sin notificador simulado

def _real_services(db, port):
    from app.composition import build_services

    notifier = PurchaseOrderEmailNotifier(
        SmtpEmailSender("127.0.0.1", port, timeout=2), "compras@community-shopping.local")

    return build_services(db, notifier)


def test_full_flow_from_catalog_to_the_email_that_the_supplier_receives(db, smtp_server):
    """Criterios 8 y 9: se envía por SMTP real y el correo llega con los datos del snapshot."""
    from app.modules.purchase_requests.models import PurchaseRequestStatus as S
    from app.modules.purchase_requests.services.purchase_request_service import PurchaseItemInput

    services = _real_services(db, smtp_server.server_address[1])
    supplier = services.suppliers.create_supplier(name="Mayorista Sur", email="ventas@mayoristasur.cl")
    product = services.catalog.create_product(supplier.id, name="Arroz grado 1", brand="Tucapel")
    small = services.catalog.create_offer(product.id, quantity=10, unit_of_measure="bolsa",
                                          unit_content="1", content_unit="kg", total_price="8000")
    large = services.catalog.create_offer(product.id, quantity=100, unit_of_measure="bolsa",
                                          unit_content="1", content_unit="kg", total_price="72000")
    request = services.purchases.create_purchase_request(
        supplier_id=supplier.id, delivery_address="Av. Los Carrera 1234, Concepción",
        contact_email="compras@comunidad.cl",
        items=[PurchaseItemInput(small.id, 3), PurchaseItemInput(large.id, 2)])

    assert smtp_server.received == []                       # crear no envía nada
    sent = services.purchases.send_purchase_request(request.id)
    services.purchases.send_purchase_request(request.id)    # reintento: no duplica

    assert sent.status == S.SENT and sent.sent_at is not None
    assert len(smtp_server.received) == 1
    delivered = smtp_server.received[0]
    assert delivered["to"] == ["ventas@mayoristasur.cl"]
    html = email_lib.message_from_bytes(delivered["data"], policy=policy.default) \
        .get_body(preferencelist=("html",)).get_content()
    for expected in [str(request.id), "Mayorista Sur", "Arroz grado 1", "10 bolsa de 1 kg", "100 bolsa de 1 kg",
                     "$8.000", "$24.000", "$72.000", "$144.000", "$168.000",
                     "Av. Los Carrera 1234, Concepción", "compras@comunidad.cl"]:
        assert expected in html, expected


def test_full_flow_with_the_smtp_server_down_marks_failed_and_can_be_retried(db, smtp_server):
    from app.modules.purchase_requests.models import PurchaseRequestStatus as S
    from app.modules.purchase_requests.services.purchase_request_service import PurchaseItemInput

    dead = _Server()
    dead_port = dead.server_address[1]
    dead.server_close()                                     # puerto sin nadie escuchando

    broken = _real_services(db, dead_port)
    supplier = broken.suppliers.create_supplier(name="Sur", email="v@sur.cl")
    offer = broken.catalog.create_offer(
        broken.catalog.create_product(supplier.id, name="Arroz").id,
        quantity=10, unit_of_measure="bolsa", total_price="8000")
    request = broken.purchases.create_purchase_request(
        supplier_id=supplier.id, delivery_address="x", contact_email="c@c.cl",
        items=[PurchaseItemInput(offer.id, 1)])

    with pytest.raises(ExternalServiceError):
        broken.purchases.send_purchase_request(request.id)

    failed = broken.purchases.get_purchase_request(request.id)
    assert failed.status == S.FAILED
    assert failed.last_error.startswith("Email delivery failed: ")
    assert "127.0.0.1" not in failed.last_error             # sin hosts ni puertos en el estado persistido

    healthy = _real_services(db, smtp_server.server_address[1])   # el SMTP vuelve
    assert healthy.purchases.send_purchase_request(request.id).status == S.SENT
    assert len(smtp_server.received) == 1
