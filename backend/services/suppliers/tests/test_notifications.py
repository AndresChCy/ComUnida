"""Correo a proveedores: contenido, plantilla HTML, SMTP simulado y errores."""

import logging
import smtplib
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.notifications.contracts import (
    PurchaseOrderLine,
    PurchaseOrderMessage,
    PurchaseOrderNotifier,
)
from app.modules.notifications.service import PurchaseOrderEmailNotifier, format_money
from app.modules.notifications.smtp import SmtpEmailSender
from app.shared.exceptions import ExternalServiceError


def _message(**overrides) -> PurchaseOrderMessage:
    data = dict(
        request_id=uuid4(),
        supplier_name="Mayorista Sur",
        supplier_email="ventas@mayoristasur.cl",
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


class RecordingSender:
    def __init__(self):
        self.messages = []

    def send(self, message):
        self.messages.append(message)


@pytest.fixture()
def sender():
    return RecordingSender()


@pytest.fixture()
def notifier(sender):
    return PurchaseOrderEmailNotifier(sender, "compras@community-shopping.local")


def _html(email) -> str:
    return email.get_body(preferencelist=("html",)).get_content()


def _text(email) -> str:
    return email.get_body(preferencelist=("plain",)).get_content()


# ----------------------------------------------------------------- contenido

def test_html_email_contains_everything_the_supplier_needs(notifier, sender):
    message = _message()

    notifier.send_purchase_order(message)

    html = _html(sender.messages[0])
    for expected in [
        str(message.request_id),                 # identificador de la solicitud
        "Mayorista Sur",                         # proveedor
        "Arroz grado 1", "Aceite de maravilla",  # productos
        "10 bolsa de 1 kg",                      # presentación del lote
        "12 botella de 0.5 L",
        "$8.000", "$24.000",                     # precio por lote y subtotal
        "$72.000", "$144.000",
        "$168.000",                              # total
        "Av. Los Carrera 1234, Concepción",      # dirección de entrega
        "compras@comunidad.cl",                  # contacto
    ]:
        assert expected in html, f"falta en el HTML: {expected}"
    # Cantidad de lotes de cada línea.
    assert ">3<" in html and ">2<" in html


def test_plain_text_alternative_is_included(notifier, sender):
    notifier.send_purchase_order(_message())

    email = sender.messages[0]
    assert email.get_content_type() == "multipart/alternative"
    text = _text(email)
    assert "Arroz grado 1" in text and "$168.000" in text and "compras@comunidad.cl" in text
    assert "no constituye una compra confirmada" in text


def test_headers(notifier, sender):
    message = _message()

    notifier.send_purchase_order(message)

    email = sender.messages[0]
    assert email["To"] == "ventas@mayoristasur.cl"
    assert email["From"] == "compras@community-shopping.local"
    assert email["Reply-To"] == "compras@comunidad.cl"          # el proveedor responde al contacto
    assert str(message.request_id) in email["Subject"]
    # Message-ID estable por solicitud: un reintento duplicado es reconocible.
    assert email["Message-ID"] == f"<purchase-request-{message.request_id}@community-shopping.local>"


def test_message_id_is_the_same_on_a_retry(notifier, sender):
    message = _message()

    notifier.send_purchase_order(message)
    notifier.send_purchase_order(message)

    assert sender.messages[0]["Message-ID"] == sender.messages[1]["Message-ID"]


def test_user_supplied_text_cannot_inject_html(notifier, sender):
    evil = '<script>alert("x")</script>'
    message = _message(
        supplier_name=evil,
        delivery_address='"><img src=x onerror=alert(1)>',
        lines=(PurchaseOrderLine(evil, 1, "u", None, None, 1, Decimal("1.00"), Decimal("1.00")),),
    )

    notifier.send_purchase_order(message)

    html = _html(sender.messages[0])
    assert "<script>" not in html
    assert "<img" not in html
    assert "&lt;script&gt;" in html


def test_header_injection_is_blocked(notifier, sender):
    message = _message(supplier_email="a@b.cl\r\nBcc: otro@x.cl")

    with pytest.raises(ExternalServiceError):
        notifier.send_purchase_order(message)

    assert sender.messages == []


def test_line_without_content_has_a_simple_presentation():
    line = PurchaseOrderLine("Sal", 20, "saco", None, None, 1, Decimal("5000"), Decimal("5000"))

    assert line.presentation == "20 saco"


def test_the_email_notifier_satisfies_the_port(notifier):
    assert isinstance(notifier, PurchaseOrderNotifier)


@pytest.mark.parametrize("amount,currency,expected", [
    (Decimal("8000.00"), "CLP", "$8.000"),
    (Decimal("1234567.00"), "CLP", "$1.234.567"),
    (Decimal("0.00"), "CLP", "$0"),
    (Decimal("1234.50"), "USD", "1,234.50 USD"),
    (Decimal("99.90"), "CLP", "99.90 CLP"),       # CLP con decimales: no se oculta información
])
def test_format_money(amount, currency, expected):
    assert format_money(amount, currency) == expected


# ------------------------------------------------------------- SMTP simulado

class FakeSMTP:
    """Reemplaza smtplib.SMTP: registra lo que ocurre, sin red."""

    instances: list = []
    failure: Exception | None = None

    def __init__(self, host, port, timeout=None, **kwargs):
        if FakeSMTP.failure is not None:
            raise FakeSMTP.failure
        self.host, self.port, self.timeout = host, port, timeout
        self.calls, self.sent = [], []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, **kwargs):
        self.calls.append("starttls")

    def login(self, username, password):
        self.calls.append(("login", username, password))

    def send_message(self, message):
        if getattr(FakeSMTP, "send_failure", None):
            raise FakeSMTP.send_failure
        self.sent.append(message)


@pytest.fixture()
def fake_smtp(monkeypatch):
    FakeSMTP.instances, FakeSMTP.failure, FakeSMTP.send_failure = [], None, None
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)

    return FakeSMTP


def _email():
    return PurchaseOrderEmailNotifier(RecordingSender(), "compras@x.cl").build_email(_message())


def test_smtp_sends_to_the_configured_server(fake_smtp):
    SmtpEmailSender("mailpit", 1025, timeout=7).send(_email())

    smtp = fake_smtp.instances[0]
    assert (smtp.host, smtp.port, smtp.timeout) == ("mailpit", 1025, 7)
    assert len(smtp.sent) == 1
    assert smtp.calls == []              # sin TLS ni login (Mailpit en desarrollo)


def test_smtp_uses_starttls_and_login_when_configured(fake_smtp):
    SmtpEmailSender("smtp.real.com", 587, username="user", password="pw", starttls=True).send(_email())

    assert fake_smtp.instances[0].calls == ["starttls", ("login", "user", "pw")]


@pytest.mark.parametrize("failure", [
    ConnectionRefusedError("[Errno 111] Connection refused"),
    TimeoutError("timed out"),
    smtplib.SMTPConnectError(421, "service not available"),
    smtplib.SMTPAuthenticationError(535, "bad credentials"),
])
def test_smtp_connection_errors_become_a_domain_error(fake_smtp, failure):
    fake_smtp.failure = failure

    with pytest.raises(ExternalServiceError) as raised:
        SmtpEmailSender("mailpit", 1025).send(_email())

    assert raised.value.message == "Could not send the purchase request email"
    assert raised.value.__cause__ is failure          # la causa se conserva para diagnóstico


def test_smtp_rejection_of_the_recipient_becomes_a_domain_error(fake_smtp):
    fake_smtp.send_failure = smtplib.SMTPRecipientsRefused({"ventas@x.cl": (550, b"no such user")})

    with pytest.raises(ExternalServiceError):
        SmtpEmailSender("mailpit", 1025).send(_email())


def test_smtp_errors_are_logged_with_detail_but_not_exposed(fake_smtp, caplog):
    fake_smtp.failure = ConnectionRefusedError("refused by smtp.internal.corp")

    with caplog.at_level(logging.ERROR, logger="app.modules.notifications.smtp"):
        with pytest.raises(ExternalServiceError) as raised:
            SmtpEmailSender("smtp.internal.corp", 25).send(_email())

    assert "smtp.internal.corp" in caplog.text                 # el log sí tiene el detalle
    assert "smtp.internal.corp" not in raised.value.message    # el cliente no
