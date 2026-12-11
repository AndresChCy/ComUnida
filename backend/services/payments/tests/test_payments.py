"""Pagos con Webpay Plus (pago inmediato) contra Transbank y community_shopping simulados."""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.models import Payment, PaymentStatus
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    NotFoundError,
    OrdersServiceUnavailableError,
    PendingFeatureError,
    PermissionDeniedError,
)
from app.transbank import TransbankError
from tests.conftest import API, FRONTEND, bearer


@pytest.fixture()
def order_id() -> str:
    return str(uuid4())


@pytest.fixture()
def user_id() -> UUID:
    return uuid4()


def _pay(client, order_id, user_id):
    # Paga el usuario del token; `user_id` en el cuerpo está deprecado y no se envía.
    return client.post(f"{API}/payments", json={"order_id": order_id}, headers=bearer(user_id))


def _return(client, **params):
    return client.post(f"{API}/payments/return", data=params, follow_redirects=False)


def _payments(session_factory) -> list[Payment]:
    with session_factory() as db:
        return list(db.scalars(select(Payment).order_by(Payment.created_at, Payment.buy_order)))


# ----------------------------------------------------------- iniciar el pago

def test_start_payment_charges_what_orders_says_the_person_owes(client, tbk, orders, order_id, user_id):
    response = _pay(client, order_id, user_id)

    assert response.status_code == 201
    body = response.json()
    assert body["amount"] == 16_500
    assert body["order_id"] == order_id
    assert body["status"] == "CREATED"
    assert body["token"] == "tok-1"
    assert body["url"] == "https://webpay.test/init"
    created = tbk.created[0]
    assert created["amount"] == 16_500
    assert created["return_url"] == "http://localhost:8001/api/v1/payments/return"
    assert created["buy_order"].startswith("CU") and len(created["buy_order"]) <= 26
    assert created["session_id"] == str(user_id)
    assert orders.prepared == [(UUID(order_id), user_id)]


@pytest.mark.parametrize(
    "error, status",
    [
        (NotFoundError("Participation not found"), 404),
        (PermissionDeniedError("Only members"), 403),
        (ConflictError("Order is closed"), 409),
        (BusinessRuleViolation("This order has no price to pay"), 422),
        (PendingFeatureError("Users integration pending"), 501),
        (OrdersServiceUnavailableError("down"), 503),
    ],
)
def test_orders_errors_are_propagated_and_nothing_is_charged(client, tbk, orders, order_id, user_id, error, status):
    orders.prepare_error = error

    response = _pay(client, order_id, user_id)

    assert response.status_code == status
    assert response.json() == {"detail": error.message}
    assert tbk.created == []
    assert _payments_count(client) == 0


def _payments_count(client) -> int:
    from app.main import app
    from app.shared.database import get_db

    db = next(app.dependency_overrides[get_db]())

    try:
        return len(list(db.scalars(select(Payment))))
    finally:
        db.close()


def test_gateway_down_gives_502_and_can_be_retried(client, tbk, order_id, user_id):
    tbk.down = True

    failed = _pay(client, order_id, user_id)
    tbk.down = False
    retried = _pay(client, order_id, user_id)

    assert failed.status_code == 502
    assert retried.status_code == 201


def test_starting_a_new_payment_abandons_the_previous_one(client, tbk, orders, session_factory, order_id, user_id):
    _pay(client, order_id, user_id)
    _pay(client, order_id, user_id)

    old = _return(client, token_ws="tok-1")

    assert "pago=rechazado" in old.headers["location"]
    assert tbk.committed == []  # el intento anterior ya no se confirma
    assert orders.settled == []  # y no hay nada que informar
    statuses = [p.status for p in _payments(session_factory)]
    assert statuses.count(PaymentStatus.CREATED) == 1
    assert statuses.count(PaymentStatus.FAILED) == 1


# ------------------------------------------------------------ volver de Transbank

def test_approved_payment_is_confirmed_and_reported_to_orders(client, tbk, orders, session_factory, order_id, user_id):
    _pay(client, order_id, user_id)

    response = _return(client, token_ws="tok-1")

    assert response.status_code == 303
    assert response.headers["location"] == f"{FRONTEND}/?pago=aprobado&pedido={order_id}"
    assert orders.settled == [
        {"order_id": UUID(order_id), "user_id": user_id, "amount": 16_500, "approved": True}
    ]
    [payment] = _payments(session_factory)
    assert payment.status == PaymentStatus.CAPTURED
    assert payment.authorization_code == "1213"
    assert payment.response_code == 0
    assert payment.settled_at is not None


def test_rejected_payment_is_reported_as_not_approved(client, tbk, orders, session_factory, order_id, user_id):
    _pay(client, order_id, user_id)
    tbk.approve = False

    response = _return(client, token_ws="tok-1")

    assert response.headers["location"] == f"{FRONTEND}/?pago=rechazado&pedido={order_id}"
    assert orders.settled[0]["approved"] is False
    assert [p.status for p in _payments(session_factory)] == [PaymentStatus.FAILED]

    tbk.approve = True
    assert _pay(client, order_id, user_id).status_code == 201  # se puede reintentar
    assert "pago=aprobado" in _return(client, token_ws="tok-2").headers["location"]


def test_cancelled_or_timed_out_payments_are_closed_without_charging(client, tbk, orders, session_factory, order_id):
    first, second = uuid4(), uuid4()
    _pay(client, order_id, first)
    _pay(client, order_id, second)

    cancelled = _return(client, TBK_TOKEN="tok-1", TBK_ORDEN_COMPRA="x", TBK_ID_SESION="y")
    timed_out = _return(client, TBK_ORDEN_COMPRA=tbk.created[1]["buy_order"], TBK_ID_SESION="y")

    assert "pago=cancelado" in cancelled.headers["location"]
    assert "pago=expirado" in timed_out.headers["location"]
    assert tbk.committed == []
    assert {p.status for p in _payments(session_factory)} == {PaymentStatus.FAILED}
    assert [s["approved"] for s in orders.settled] == [False, False]


def test_returning_twice_confirms_and_reports_the_payment_once(client, tbk, orders, order_id, user_id):
    _pay(client, order_id, user_id)

    first = _return(client, token_ws="tok-1")
    second = _return(client, token_ws="tok-1")

    assert first.headers["location"] == second.headers["location"]
    assert tbk.committed == ["tok-1"]
    assert len(orders.settled) == 1


def test_return_with_unknown_data_goes_back_to_the_frontend(client, tbk):
    unknown_token = _return(client, token_ws="no-existe")
    nothing = client.get(f"{API}/payments/return", follow_redirects=False)

    assert unknown_token.status_code == 303
    assert unknown_token.headers["location"] == f"{FRONTEND}/?pago=error"
    assert nothing.headers["location"] == f"{FRONTEND}/?pago=error"


def test_transbank_failure_while_confirming_does_not_charge(client, tbk, orders, order_id, user_id):
    _pay(client, order_id, user_id)

    def broken(token):
        raise TransbankError("boom")

    tbk.commit = broken

    response = _return(client, token_ws="tok-1")

    assert "pago=error" in response.headers["location"]
    assert [s["approved"] for s in orders.settled] == [False]


# ---------------------------------------- community_shopping no responde al informar

def test_approved_payment_is_kept_when_orders_is_down_and_reported_later(
    client, tbk, orders, session_factory, order_id, user_id
):
    _pay(client, order_id, user_id)
    orders.settle_down = True

    first = _return(client, token_ws="tok-1")

    # El dinero ya se cobró: la persona ve "aprobado" aunque Orders no se enteró.
    assert first.headers["location"] == f"{FRONTEND}/?pago=aprobado&pedido={order_id}"
    [payment] = _payments(session_factory)
    assert payment.status == PaymentStatus.CAPTURED
    assert payment.settled_at is None
    assert orders.settled == []

    orders.settle_down = False
    second = _return(client, token_ws="tok-1")  # reintento

    assert second.headers["location"] == first.headers["location"]
    assert tbk.committed == ["tok-1"]  # no se vuelve a confirmar en Transbank
    assert [s["approved"] for s in orders.settled] == [True]
    assert _payments(session_factory)[0].settled_at is not None


# ------------------------------------------------------------------- modelo

def _payment(**overrides) -> Payment:
    values = {
        "participant_id": uuid4(),
        "order_id": uuid4(),
        "user_id": uuid4(),
        "buy_order": "CU-0001",
        "session_id": "sesion-1",
        "amount": 16_500,
    }
    values.update(overrides)

    return Payment(**values)


def test_payment_defaults_to_created(session_factory):
    with session_factory() as db:
        db.add(_payment())
        db.commit()
        saved = db.scalar(select(Payment))

    assert saved.status == PaymentStatus.CREATED


def test_buy_order_must_be_unique(session_factory):
    from sqlalchemy.exc import IntegrityError

    with session_factory() as db, pytest.raises(IntegrityError):
        db.add(_payment())
        db.add(_payment())
        db.commit()


def test_a_participation_has_one_payment_in_progress_at_a_time(session_factory):
    from sqlalchemy.exc import IntegrityError

    participant = uuid4()

    with session_factory() as db, pytest.raises(IntegrityError):
        db.add(_payment(participant_id=participant, buy_order="CU-0001"))
        db.add(_payment(participant_id=participant, buy_order="CU-0002"))
        db.commit()


def test_new_payments_are_allowed_after_failed_or_approved_ones(session_factory):
    participant = uuid4()

    with session_factory() as db:
        db.add(_payment(participant_id=participant, buy_order="CU-0001", status=PaymentStatus.FAILED))
        db.add(_payment(participant_id=participant, buy_order="CU-0002", status=PaymentStatus.CAPTURED))
        db.add(_payment(participant_id=participant, buy_order="CU-0003"))
        db.commit()

        assert len(list(db.scalars(select(Payment)))) == 3


def test_payment_amount_must_be_positive(session_factory):
    from sqlalchemy.exc import IntegrityError

    with session_factory() as db, pytest.raises(IntegrityError):
        db.add(_payment(amount=0))
        db.commit()


def test_payments_table_has_no_foreign_keys():
    """Pedidos, participaciones y usuarios viven en otros servicios."""
    from app.shared.database import Base

    assert set(Base.metadata.tables) == {"payments"}
    assert not Base.metadata.tables["payments"].foreign_keys
