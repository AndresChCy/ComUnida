"""Pagos con Webpay Plus (pago inmediato) contra un Transbank simulado.

El cliente real nunca se usa en las pruebas: `FakeTransbank` registra lo que se
le pide y responde lo que cada prueba necesita.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import select

from app.dependencies import get_transbank_client
from app.main import app
from app.modules.orders.models import OrderParticipant
from app.modules.orders.public import OrdersPublic
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.payments.services.payment_service import PaymentService
from app.modules.payments.transbank import (
    TransbankError,
    TransbankResult,
    TransbankTransaction,
)
from tests.conftest import API
from tests.test_orders_pricing import _add, _join, _priced_order, scenario  # noqa: F401

FRONTEND = "http://localhost:5173"


class FakeTransbank:
    def __init__(self) -> None:
        self.created: list[dict] = []
        self.committed: list[str] = []
        self.approve = True
        self.down = False

    def create(self, buy_order, session_id, amount, return_url):
        if self.down:
            raise TransbankError("Could not reach Transbank")

        token = f"tok-{len(self.created) + 1}"
        self.created.append({
            "token": token,
            "buy_order": buy_order,
            "session_id": session_id,
            "amount": amount,
            "return_url": return_url,
        })

        return TransbankTransaction(token=token, url="https://webpay.test/init")

    def commit(self, token):
        self.committed.append(token)
        amount = next(c["amount"] for c in self.created if c["token"] == token)

        if self.approve:
            return TransbankResult("AUTHORIZED", 0, amount, "1213", {"status": "AUTHORIZED"})

        return TransbankResult("FAILED", -1, amount, None, {"status": "FAILED"})


@pytest.fixture()
def tbk(client):
    fake = FakeTransbank()
    app.dependency_overrides[get_transbank_client] = lambda: fake

    return fake


def _pay(client, order_id, user_id):
    return client.post(
        f"{API}/payments", json={"order_id": order_id, "user_id": str(user_id)}
    )


def _return(client, **params):
    return client.post(f"{API}/payments/return", data=params, follow_redirects=False)


def _mine(client, order_id, user_id) -> dict:
    people = client.get(f"{API}/orders/{order_id}/participants").json()

    return next(p for p in people if p["user_id"] == str(user_id))


def _payments(session_factory) -> list[Payment]:
    with session_factory() as db:
        return list(db.scalars(select(Payment).order_by(Payment.created_at, Payment.buy_order)))


def _expire_reservation(session_factory, order_id, user_id):
    with session_factory() as db:
        participant = db.scalar(
            select(OrderParticipant).where(
                OrderParticipant.order_id == UUID(order_id),
                OrderParticipant.user_id == user_id,
            )
        )
        participant.reserved_until = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()


def _paid_order(client, tbk, scenario, units=5):
    """Pedido de 60 unidades ($3.300 c/u) donde `member` ya pagó `units`."""
    order = _priced_order(client, scenario)
    member = scenario["member"]
    assert _join(client, order["id"], member, units).status_code == 201
    assert _pay(client, order["id"], member).status_code == 201
    assert _return(client, token_ws=tbk.created[-1]["token"]).status_code == 303

    return order


# ----------------------------------------------------------- iniciar el pago

def test_start_payment_charges_what_the_person_owes(client, tbk, scenario):
    order = _priced_order(client, scenario)
    member = scenario["member"]
    _join(client, order["id"], member, 5)

    response = _pay(client, order["id"], member)

    assert response.status_code == 201
    body = response.json()
    assert body["amount"] == 5 * 3_300
    assert body["status"] == "CREATED"
    assert body["token"] == "tok-1"
    assert body["url"] == "https://webpay.test/init"
    created = tbk.created[0]
    assert created["amount"] == 16_500
    assert created["return_url"].endswith("/api/v1/payments/return")
    assert created["buy_order"].startswith("CU") and len(created["buy_order"]) <= 26
    assert created["session_id"] == str(member)


def test_start_payment_holds_the_units_from_that_moment(client, tbk, scenario):
    order = _priced_order(client, scenario)
    member = scenario["member"]
    _join(client, order["id"], member, 5)

    _pay(client, order["id"], member)

    reserved = datetime.fromisoformat(_mine(client, order["id"], member)["reserved_until"])
    now = datetime.now(timezone.utc)
    assert now + timedelta(minutes=9) < reserved.replace(tzinfo=reserved.tzinfo or timezone.utc) < now + timedelta(minutes=11)


def test_cannot_pay_without_participating_or_being_a_member(client, tbk, scenario, make_user):
    order = _priced_order(client, scenario)

    assert _pay(client, order["id"], scenario["member"]).status_code == 404
    assert _pay(client, order["id"], make_user()).status_code == 403
    assert tbk.created == []


def test_cannot_pay_in_a_closed_order_or_with_an_expired_reservation(client, tbk, scenario, session_factory):
    order = _priced_order(client, scenario)
    member, member2 = scenario["member"], scenario["member2"]
    _join(client, order["id"], member, 2)
    _join(client, order["id"], member2, 2)
    _expire_reservation(session_factory, order["id"], member2)

    expired = _pay(client, order["id"], member2)
    closed = client.patch(
        f"{API}/orders/{order['id']}/status",
        json={"user_id": str(scenario["creator"]), "status": "CLOSED"},
    )
    after_close = _pay(client, order["id"], member)

    assert expired.status_code == 409
    assert closed.status_code == 200
    assert after_close.status_code == 409
    assert tbk.created == []


def test_nothing_to_pay_once_everything_is_paid(client, tbk, scenario):
    order = _paid_order(client, tbk, scenario)

    again = _pay(client, order["id"], scenario["member"])

    assert again.status_code == 409


def test_gateway_down_gives_502_and_keeps_the_reservation(client, tbk, scenario):
    order = _priced_order(client, scenario)
    member = scenario["member"]
    _join(client, order["id"], member, 5)
    tbk.down = True

    failed = _pay(client, order["id"], member)
    tbk.down = False
    retried = _pay(client, order["id"], member)

    assert failed.status_code == 502
    assert retried.status_code == 201
    assert _mine(client, order["id"], member)["payment_status"] == "PENDING"


# ------------------------------------------------------------ volver de Transbank

def test_approved_payment_marks_the_participation_as_paid(client, tbk, scenario, session_factory):
    order = _priced_order(client, scenario)
    member = scenario["member"]
    _join(client, order["id"], member, 5)
    _pay(client, order["id"], member)

    response = _return(client, token_ws="tok-1")

    assert response.status_code == 303
    assert response.headers["location"] == f"{FRONTEND}/?pago=aprobado&pedido={order['id']}"
    mine = _mine(client, order["id"], member)
    assert mine["payment_status"] == "CAPTURED"
    assert mine["amount_paid"] == 16_500
    assert mine["reserved_until"] is None
    [payment] = _payments(session_factory)
    assert payment.status == PaymentStatus.CAPTURED
    assert payment.authorization_code == "1213"
    assert payment.response_code == 0


def test_paid_units_do_not_expire_and_cannot_be_withdrawn(client, tbk, scenario):
    order = _paid_order(client, tbk, scenario)
    member = scenario["member"]

    leave = client.delete(f"{API}/orders/{order['id']}/participants/{member}")

    assert leave.status_code == 409
    assert _mine(client, order["id"], member)["payment_status"] == "CAPTURED"


def test_rejected_payment_keeps_the_reservation_and_can_be_retried(client, tbk, scenario, session_factory):
    order = _priced_order(client, scenario)
    member = scenario["member"]
    _join(client, order["id"], member, 5)
    _pay(client, order["id"], member)
    tbk.approve = False

    rejected = _return(client, token_ws="tok-1")

    assert rejected.headers["location"] == f"{FRONTEND}/?pago=rechazado&pedido={order['id']}"
    assert _mine(client, order["id"], member)["payment_status"] == "PENDING"
    assert _mine(client, order["id"], member)["amount_paid"] == 0

    tbk.approve = True
    assert _pay(client, order["id"], member).status_code == 201
    approved = _return(client, token_ws="tok-2")

    assert "pago=aprobado" in approved.headers["location"]
    assert _mine(client, order["id"], member)["payment_status"] == "CAPTURED"
    assert [p.status for p in _payments(session_factory)].count(PaymentStatus.FAILED) == 1


def test_cancelled_or_timed_out_payments_are_closed_without_charging(client, tbk, scenario, session_factory):
    order = _priced_order(client, scenario)
    member, member2 = scenario["member"], scenario["member2"]
    _join(client, order["id"], member, 5)
    _join(client, order["id"], member2, 5)
    _pay(client, order["id"], member)
    _pay(client, order["id"], member2)

    cancelled = _return(client, TBK_TOKEN="tok-1", TBK_ORDEN_COMPRA="x", TBK_ID_SESION="y")
    timed_out = _return(client, TBK_ORDEN_COMPRA=tbk.created[1]["buy_order"], TBK_ID_SESION="y")

    assert "pago=cancelado" in cancelled.headers["location"]
    assert "pago=expirado" in timed_out.headers["location"]
    assert tbk.committed == []
    assert {p.status for p in _payments(session_factory)} == {PaymentStatus.FAILED}
    assert _mine(client, order["id"], member)["payment_status"] == "PENDING"


def test_returning_twice_confirms_the_payment_once(client, tbk, scenario):
    order = _priced_order(client, scenario)
    member = scenario["member"]
    _join(client, order["id"], member, 5)
    _pay(client, order["id"], member)

    first = _return(client, token_ws="tok-1")
    second = _return(client, token_ws="tok-1")

    assert first.headers["location"] == second.headers["location"]
    assert tbk.committed == ["tok-1"]
    assert _mine(client, order["id"], member)["amount_paid"] == 16_500


def test_starting_a_new_payment_abandons_the_previous_one(client, tbk, scenario, session_factory):
    order = _priced_order(client, scenario)
    member = scenario["member"]
    _join(client, order["id"], member, 5)
    _pay(client, order["id"], member)
    _pay(client, order["id"], member)

    old = _return(client, token_ws="tok-1")

    assert "pago=rechazado" in old.headers["location"]
    assert tbk.committed == []  # el intento anterior ya no se confirma
    assert [p.status for p in _payments(session_factory)].count(PaymentStatus.CREATED) == 1


def test_return_with_unknown_data_goes_back_to_the_frontend(client, tbk):
    unknown_token = _return(client, token_ws="no-existe")
    nothing = client.get(f"{API}/payments/return", follow_redirects=False)

    assert unknown_token.status_code == 303
    assert unknown_token.headers["location"] == f"{FRONTEND}/?pago=error"
    assert nothing.headers["location"] == f"{FRONTEND}/?pago=error"


def test_transbank_failure_while_confirming_does_not_charge(client, tbk, scenario):
    order = _priced_order(client, scenario)
    member = scenario["member"]
    _join(client, order["id"], member, 5)
    _pay(client, order["id"], member)

    def broken(token):
        raise TransbankError("boom")

    tbk.commit = broken

    response = _return(client, token_ws="tok-1")

    assert "pago=error" in response.headers["location"]
    assert _mine(client, order["id"], member)["payment_status"] == "PENDING"


# ------------------------------------------------- unidades extra tras pagar

def test_extra_units_are_reserved_and_added_only_after_the_second_payment(client, tbk, scenario):
    order = _paid_order(client, tbk, scenario)  # member pagó 5 = $16.500
    member = scenario["member"]

    added = _add(client, order["id"], member, 3)

    assert added.status_code == 200
    body = added.json()
    assert body["amount_paid"] == 16_500
    assert [(i["product_id"], Decimal(i["quantity"])) for i in body["item_quantities"]] == [("arroz", Decimal(5))]
    assert body["pending_amount"] == 3 * 3_300

    second = _pay(client, order["id"], member)

    assert second.status_code == 201
    assert second.json()["amount"] == 9_900  # solo la diferencia
    _return(client, token_ws=tbk.created[-1]["token"])

    mine = _mine(client, order["id"], member)
    assert [(i["product_id"], Decimal(i["quantity"])) for i in mine["item_quantities"]] == [("arroz", Decimal(8))]
    assert mine["amount_due"] == 26_400
    assert mine["amount_paid"] == 26_400
    assert mine["pending_items"] is None
    assert mine["pending_amount"] is None
    assert mine["payment_status"] == "CAPTURED"


def test_reserved_extra_units_count_toward_the_goal(client, tbk, scenario):
    order = _paid_order(client, tbk, scenario)  # member: 5 de 60
    _add(client, order["id"], scenario["member"], 3)  # +3 apartadas

    too_many = _join(client, order["id"], scenario["member2"], 53)  # 5 + 3 + 53 > 60
    fits = _join(client, order["id"], scenario["member2"], 52)

    assert too_many.status_code == 409
    assert fits.status_code == 201


def test_failed_second_payment_releases_the_extra_units(client, tbk, scenario):
    order = _paid_order(client, tbk, scenario)
    member = scenario["member"]
    _add(client, order["id"], member, 3)
    _pay(client, order["id"], member)
    tbk.approve = False

    _return(client, token_ws=tbk.created[-1]["token"])

    mine = _mine(client, order["id"], member)
    assert mine["payment_status"] == "CAPTURED"  # lo ya pagado sigue siendo suyo
    assert mine["amount_paid"] == 16_500
    assert mine["pending_items"] is None
    assert _join(client, order["id"], scenario["member2"], 55).status_code == 201  # 60 - 5


def test_expired_extra_units_are_released(client, tbk, scenario, session_factory):
    order = _paid_order(client, tbk, scenario)
    member = scenario["member"]
    _add(client, order["id"], member, 3)
    _expire_reservation(session_factory, order["id"], member)

    assert _pay(client, order["id"], member).status_code == 409  # nada que pagar
    assert _join(client, order["id"], scenario["member2"], 55).status_code == 201


def test_extra_units_can_be_added_several_times_before_paying(client, tbk, scenario):
    order = _paid_order(client, tbk, scenario)
    member = scenario["member"]

    _add(client, order["id"], member, 2)
    second = _add(client, order["id"], member, 3).json()

    assert [(i["product_id"], Decimal(i["quantity"])) for i in second["pending_items"]] == [("arroz", Decimal(5))]
    assert second["pending_amount"] == 5 * 3_300
    assert _pay(client, order["id"], member).json()["amount"] == 5 * 3_300


# ------------------------------------------------------------ arquitectura

def test_payments_depend_on_the_orders_public_interface():
    assert PaymentService.__init__.__annotations__["orders"] is OrdersPublic
