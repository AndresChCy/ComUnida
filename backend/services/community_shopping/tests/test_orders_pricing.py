"""Pedidos con precio: lotes, envío, monto a pagar y estado de pago."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.modules.catalog.models import ProductLot
from app.modules.communities.public import CommunityRole
from app.modules.orders.models import Order, OrderParticipant, ParticipantPaymentStatus
from app.modules.payments.models import Payment, PaymentStatus
from tests.conftest import API


@pytest.fixture()
def scenario(make_user, make_community, make_product):
    creator, member, member2 = (make_user() for _ in range(3))
    community_id = make_community(
        members=[
            (creator, CommunityRole.MEMBER),
            (member, CommunityRole.MEMBER),
            (member2, CommunityRole.MEMBER),
        ]
    )
    # Lote de 30 unidades a $90.000.
    make_product("arroz", name="Arroz grado 1", lot_units=30, lot_price=90_000)

    return {"creator": creator, "member": member, "member2": member2, "community_id": community_id}


def _priced_item(product_id="arroz", lots=2, **extra):
    return {"product_id": product_id, "lots": lots, **extra}


def _create(client, scenario, items, **overrides):
    return client.post(
        f"{API}/orders",
        json={
            "community_id": str(scenario["community_id"]),
            "created_by": str(scenario["creator"]),
            "title": "Compra mayorista",
            "items": items,
            **overrides,
        },
    )


def _join(client, order_id, user_id, quantity, product_id="arroz"):
    return client.post(
        f"{API}/orders/{order_id}/participants",
        json={"user_id": str(user_id), "items": [{"product_id": product_id, "quantity": str(quantity)}]},
    )


def _priced_order(client, scenario, **item_overrides):
    response = _create(client, scenario, [_priced_item(**item_overrides)])
    assert response.status_code == 201, response.text

    return response.json()


def _participant(session_factory, order_id, user_id) -> OrderParticipant:
    with session_factory() as db:
        return db.scalar(
            select(OrderParticipant).where(
                OrderParticipant.order_id == UUID(order_id),
                OrderParticipant.user_id == user_id,
            )
        )


def _in_days(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


# ----------------------------------------------------------------- creación

def test_priced_order_takes_its_prices_from_the_catalog(client, scenario):
    order = _priced_order(client, scenario)

    item = order["items"][0]
    assert item["product_name"] == "Arroz grado 1"
    assert item["unit"] == "UNIT"
    assert Decimal(item["goal_amount"]) == 60  # 2 lotes × 30 unidades
    assert item["lots"] == 2
    assert item["lot_units"] == 30
    assert item["lot_price"] == 90_000
    assert item["subtotal"] == 180_000
    assert item["shipping_amount"] == 18_000
    assert item["unit_price"] == 3_300
    assert order["shipping_rate_bps"] == 1000
    assert Decimal(order["goal_amount"]) == 60


def test_client_cannot_set_prices(client, scenario):
    # Los campos de precio que envíe el cliente se ignoran: manda el catálogo.
    order = _priced_order(client, scenario, lot_price=1, lot_units=1, unit_price=1)

    assert order["items"][0]["lot_price"] == 90_000
    assert order["items"][0]["unit_price"] == 3_300


@pytest.mark.parametrize("extra", [{"goal_amount": "60"}, {"unit": "KG"}])
def test_lots_cannot_come_with_goal_amount_or_unit(client, scenario, extra):
    assert _create(client, scenario, [_priced_item(**extra)]).status_code == 422


def test_a_line_needs_lots_or_a_goal(client, scenario):
    assert _create(client, scenario, [{"product_id": "arroz"}]).status_code == 422
    assert _create(client, scenario, [{"product_id": "arroz", "unit": "KG"}]).status_code == 422


@pytest.mark.parametrize("lots", [0, -1])
def test_lots_must_be_positive(client, scenario, lots):
    assert _create(client, scenario, [_priced_item(lots=lots)]).status_code == 422


def test_unknown_or_inactive_product_is_404(client, scenario, make_product):
    make_product("viejo", is_active=False)

    assert _create(client, scenario, [_priced_item("no-existe")]).status_code == 404
    assert _create(client, scenario, [_priced_item("viejo")]).status_code == 404


def test_an_order_cannot_mix_priced_and_unpriced_lines(client, scenario):
    items = [
        _priced_item("arroz"),
        {"product_id": "fideos", "unit": "UNIT", "goal_amount": "10"},
    ]

    assert _create(client, scenario, items).status_code == 422


def test_legacy_orders_keep_working_without_prices(client, scenario):
    response = _create(client, scenario, [{"product_id": "arroz", "unit": "KG", "goal_amount": "10"}])

    assert response.status_code == 201
    body = response.json()
    assert body["items"][0]["unit_price"] is None
    assert body["items"][0]["lots"] is None
    assert body["shipping_rate_bps"] is None
    assert body["closing_at"] is None  # sin precio no se impone duración


def test_priced_order_gets_a_default_closing_date(client, scenario):
    assert _priced_order(client, scenario)["closing_at"] is not None


def test_priced_order_accepts_a_closing_date_within_the_maximum(client, scenario):
    response = _create(client, scenario, [_priced_item()], closing_at=_in_days(3))

    assert response.status_code == 201


def test_priced_order_cannot_outlast_the_authorization(client, scenario):
    response = _create(client, scenario, [_priced_item()], closing_at=_in_days(30))

    assert response.status_code == 422


def test_order_keeps_its_price_if_the_catalog_changes(client, scenario, session_factory):
    order = _priced_order(client, scenario)

    with session_factory() as db:
        lot = db.get(ProductLot, "arroz-lote-30")
        lot.price = 500_000
        db.commit()

    assert _join(client, order["id"], scenario["member"], 1).json()["amount_due"] == 3_300
    assert client.get(f"{API}/orders/{order['id']}").json()["items"][0]["unit_price"] == 3_300


# ---------------------------------------------------------------- cotización

def _quote(client, items):
    return client.post(f"{API}/orders/quote", json={"items": items})


def test_quote_shows_the_cost_without_creating_anything(client, scenario, session_factory):
    response = _quote(client, [{"product_id": "arroz", "lots": 2}])

    assert response.status_code == 200
    body = response.json()
    line = body["items"][0]
    assert line["product_name"] == "Arroz grado 1"
    assert line["total_units"] == 60
    assert line["subtotal"] == 180_000
    assert line["shipping_amount"] == 18_000
    assert line["total"] == 198_000
    assert line["unit_price"] == 3_300
    assert (body["subtotal"], body["shipping_amount"], body["total"]) == (180_000, 18_000, 198_000)
    assert body["shipping_rate_bps"] == 1000

    with session_factory() as db:
        assert db.scalar(select(Order)) is None


def test_quote_adds_up_several_products(client, scenario, make_product):
    make_product("aceite", name="Aceite", lot_units=20, lot_price=36_000)

    body = _quote(client, [{"product_id": "arroz", "lots": 1}, {"product_id": "aceite", "lots": 2}]).json()

    # arroz: 90.000 + 9.000 = 99.000; aceite: 72.000 + 7.200 = 79.200
    assert body["subtotal"] == 162_000
    assert body["shipping_amount"] == 16_200
    assert body["total"] == 178_200
    assert [line["unit_price"] for line in body["items"]] == [3_300, 1_980]


def test_quote_matches_what_the_order_stores(client, scenario):
    quoted = _quote(client, [{"product_id": "arroz", "lots": 3}]).json()["items"][0]

    created = _priced_order(client, scenario, lots=3)["items"][0]

    assert created["unit_price"] == quoted["unit_price"]
    assert created["subtotal"] == quoted["subtotal"]
    assert created["shipping_amount"] == quoted["shipping_amount"]


def test_quote_of_unknown_product_is_404(client, scenario):
    assert _quote(client, [{"product_id": "no-existe", "lots": 1}]).status_code == 404


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{"product_id": "arroz", "lots": 0}],
        [{"product_id": "arroz", "lots": 1}, {"product_id": "arroz", "lots": 2}],
    ],
)
def test_invalid_quotes_are_rejected(client, scenario, items):
    assert _quote(client, items).status_code == 422


# ------------------------------------------------------------ monto a pagar

def test_joining_computes_the_amount_due(client, scenario):
    order = _priced_order(client, scenario)

    response = _join(client, order["id"], scenario["member"], 5)

    assert response.status_code == 201
    body = response.json()
    assert body["amount_due"] == 16_500  # 5 × 3.300
    assert body["payment_status"] == "PENDING"
    assert body["reserved_until"] is None  # RESERVATION_MINUTES=0


def test_amount_due_is_null_without_prices(client, scenario):
    order = _create(client, scenario, [{"product_id": "arroz", "unit": "KG", "goal_amount": "10"}]).json()

    body = _join(client, order["id"], scenario["member"], 2).json()

    assert body["amount_due"] is None
    assert body["payment_status"] == "PENDING"


def test_priced_lines_are_sold_in_whole_units(client, scenario):
    order = _priced_order(client, scenario)

    assert _join(client, order["id"], scenario["member"], "2.5").status_code == 422


def test_cannot_take_more_units_than_remain(client, scenario):
    order = _priced_order(client, scenario)  # 60 unidades

    assert _join(client, order["id"], scenario["member"], 40).status_code == 201
    assert _join(client, order["id"], scenario["member2"], 21).status_code == 409
    assert _join(client, order["id"], scenario["member2"], 20).status_code == 201


# ----------------------------------------------------- reserva y estado de pago

def test_expired_reservation_releases_the_units(client, scenario, session_factory):
    order = _priced_order(client, scenario, lots=1)  # 30 unidades

    assert _join(client, order["id"], scenario["member"], 30).status_code == 201
    assert _join(client, order["id"], scenario["member2"], 1).status_code == 409

    with session_factory() as db:
        participant = db.scalar(select(OrderParticipant))
        participant.reserved_until = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    assert _join(client, order["id"], scenario["member2"], 30).status_code == 201


def test_user_with_an_expired_reservation_can_try_again(client, scenario, session_factory):
    order = _priced_order(client, scenario, lots=1)
    first = _join(client, order["id"], scenario["member"], 10).json()

    with session_factory() as db:
        participant = db.scalar(select(OrderParticipant))
        participant.reserved_until = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    again = _join(client, order["id"], scenario["member"], 4)

    assert again.status_code == 201
    assert again.json()["id"] == first["id"]  # reutiliza su fila
    # 1 lote de 30 unidades a $90.000 + 10 % de envío = $3.300 por unidad.
    assert again.json()["amount_due"] == 4 * 3_300
    assert again.json()["payment_status"] == "PENDING"


def test_authorized_payment_keeps_the_units_without_expiring(client, scenario, session_factory):
    order = _priced_order(client, scenario, lots=1)
    _join(client, order["id"], scenario["member"], 30)

    with session_factory() as db:
        participant = db.scalar(select(OrderParticipant))
        participant.payment_status = ParticipantPaymentStatus.AUTHORIZED
        participant.reserved_until = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()

    assert _join(client, order["id"], scenario["member2"], 1).status_code == 409


@pytest.mark.parametrize(
    "status", [ParticipantPaymentStatus.AUTHORIZED, ParticipantPaymentStatus.CAPTURED]
)
def test_paid_participation_cannot_be_withdrawn(client, scenario, session_factory, status):
    order = _priced_order(client, scenario)
    _join(client, order["id"], scenario["member"], 5)

    with session_factory() as db:
        participant = db.scalar(select(OrderParticipant))
        participant.payment_status = status
        db.commit()

    response = client.delete(f"{API}/orders/{order['id']}/participants/{scenario['member']}")

    assert response.status_code == 409


def test_unpaid_participation_can_be_withdrawn_and_frees_units(client, scenario):
    order = _priced_order(client, scenario, lots=1)
    _join(client, order["id"], scenario["member"], 30)

    response = client.delete(f"{API}/orders/{order['id']}/participants/{scenario['member']}")

    assert response.status_code == 200
    assert _join(client, order["id"], scenario["member2"], 30).status_code == 201


# ------------------------------------------------------------ tabla payments

def _payment(participant, **overrides) -> Payment:
    values = {
        "participant_id": participant.id,
        "order_id": participant.order_id,
        "user_id": participant.user_id,
        "buy_order": "CU-0001",
        "session_id": "sesion-1",
        "amount": 16_500,
    }
    values.update(overrides)

    return Payment(**values)


@pytest.fixture()
def participant(client, scenario, session_factory):
    order = _priced_order(client, scenario)
    _join(client, order["id"], scenario["member"], 5)

    return _participant(session_factory, order["id"], scenario["member"])


def test_payment_defaults_to_created(session_factory, participant):
    with session_factory() as db:
        db.add(_payment(participant))
        db.commit()

        saved = db.scalar(select(Payment))

    assert saved.status == PaymentStatus.CREATED
    assert saved.amount == 16_500
    assert saved.token is None


def test_buy_order_must_be_unique(session_factory, participant):
    with session_factory() as db:
        db.add(_payment(participant, status=PaymentStatus.FAILED))
        db.add(_payment(participant, status=PaymentStatus.FAILED))

        with pytest.raises(IntegrityError):
            db.commit()


def test_a_participation_has_one_payment_in_progress_at_a_time(session_factory, participant):
    with session_factory() as db:
        db.add(_payment(participant, buy_order="CU-0001"))
        db.add(_payment(participant, buy_order="CU-0002"))

        with pytest.raises(IntegrityError):
            db.commit()


def test_a_new_payment_is_allowed_after_a_failed_one(session_factory, participant):
    with session_factory() as db:
        db.add(_payment(participant, buy_order="CU-0001", status=PaymentStatus.FAILED))
        db.add(_payment(participant, buy_order="CU-0002", status=PaymentStatus.RELEASED))
        db.add(_payment(participant, buy_order="CU-0003"))
        db.commit()

        assert len(list(db.scalars(select(Payment)))) == 3


def test_a_new_payment_is_allowed_after_an_approved_one(session_factory, participant):
    # Para pagar solo las unidades extra después del primer pago.
    with session_factory() as db:
        db.add(_payment(participant, buy_order="CU-0001", status=PaymentStatus.CAPTURED))
        db.add(_payment(participant, buy_order="CU-0002"))
        db.commit()

        assert len(list(db.scalars(select(Payment)))) == 2


def test_payment_amount_must_be_positive(session_factory, participant):
    with session_factory() as db:
        db.add(_payment(participant, amount=0))

        with pytest.raises(IntegrityError):
            db.commit()


# ------------------------------------------------------- lotes y contenido

def test_order_line_keeps_the_lot_and_the_content_per_unit(client, scenario, make_product):
    make_product(
        "arroz-1kg", name="Arroz 1 kg", lot_units=24, lot_price=28_800,
        content_amount=1000, content_unit="G",
    )

    item = _create(client, scenario, [{"product_id": "arroz-1kg", "lots": 1}]).json()["items"][0]

    assert item["lot_id"] == "arroz-1kg-lote-24"
    assert item["content_amount"] == 1000
    assert item["content_unit"] == "G"
    assert item["lot_units"] == 24


def test_product_with_several_lots_requires_choosing_one(client, scenario, make_product):
    make_product("aceite", name="Aceite", lot_units=20, lot_price=36_000, extra_lots=[(40, 70_000)])

    without_lot = _quote(client, [{"product_id": "aceite", "lots": 1}])
    chosen = _quote(client, [{"product_id": "aceite", "lot_id": "aceite-lote-40", "lots": 1}])

    assert without_lot.status_code == 422
    assert chosen.status_code == 200
    line = chosen.json()["items"][0]
    assert line["lot_id"] == "aceite-lote-40"
    assert line["total_units"] == 40
    assert line["subtotal"] == 70_000
    assert line["unit_price"] == 1_925  # (70.000 + 7.000) / 40


def test_unknown_lot_is_404(client, scenario):
    response = _quote(client, [{"product_id": "arroz", "lot_id": "no-existe", "lots": 1}])

    assert response.status_code == 404


def test_lot_id_needs_lots(client, scenario):
    item = {"product_id": "arroz", "lot_id": "arroz-lote-30", "goal_amount": "10", "unit": "KG"}

    assert _create(client, scenario, [item]).status_code == 422


# ------------------------------------------- sumar unidades sin retirarse

def _add(client, order_id, user_id, quantity, product_id="arroz"):
    return client.patch(
        f"{API}/orders/{order_id}/participants/{user_id}",
        json={"items": [{"product_id": product_id, "quantity": str(quantity)}]},
    )


def test_participant_can_add_units_without_leaving(client, scenario):
    order = _priced_order(client, scenario)  # 60 unidades a $3.300
    member = scenario["member"]
    first = _join(client, order["id"], member, 5)

    response = _add(client, order["id"], member, 3)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == first.json()["id"]  # misma participación
    assert [(i["product_id"], Decimal(i["quantity"])) for i in body["item_quantities"]] == [("arroz", Decimal(8))]
    assert body["amount_due"] == 8 * 3_300
    assert body["payment_status"] == "PENDING"


def test_added_units_count_toward_the_goal(client, scenario):
    order = _priced_order(client, scenario)  # 60 unidades
    assert _join(client, order["id"], scenario["member"], 50).status_code == 201
    assert _join(client, order["id"], scenario["member2"], 5).status_code == 201

    over = _add(client, order["id"], scenario["member2"], 6)  # quedan 5
    exact = _add(client, order["id"], scenario["member2"], 5)

    assert over.status_code == 409
    assert exact.status_code == 200
    assert exact.json()["amount_due"] == 10 * 3_300


def test_cannot_add_with_decimals_or_without_participating(client, scenario):
    order = _priced_order(client, scenario)
    member = scenario["member"]

    not_participating = _add(client, order["id"], member, 1)
    _join(client, order["id"], member, 2)
    decimals = _add(client, order["id"], member, "1.5")

    assert not_participating.status_code == 404
    assert decimals.status_code == 422


def test_cannot_add_after_withdrawing(client, scenario, session_factory):
    order = _priced_order(client, scenario)
    member, member2 = scenario["member"], scenario["member2"]
    _join(client, order["id"], member, 2)
    _join(client, order["id"], member2, 2)
    client.delete(f"{API}/orders/{order['id']}/participants/{member}")

    assert _add(client, order["id"], member, 1).status_code == 409  # se había retirado


def test_paid_participant_reserves_extra_units_instead_of_changing_what_was_paid(
    client, scenario, session_factory
):
    order = _priced_order(client, scenario)  # 60 unidades a $3.300
    member2 = scenario["member2"]
    _join(client, order["id"], member2, 2)

    with session_factory() as db:
        paid = db.scalar(select(OrderParticipant).where(OrderParticipant.user_id == member2))
        paid.payment_status = ParticipantPaymentStatus.CAPTURED
        paid.amount_paid = 2 * 3_300
        db.commit()

    response = _add(client, order["id"], member2, 1)

    assert response.status_code == 200
    body = response.json()
    assert [(i["product_id"], Decimal(i["quantity"])) for i in body["item_quantities"]] == [("arroz", Decimal(2))]
    assert [(i["product_id"], Decimal(i["quantity"])) for i in body["pending_items"]] == [("arroz", Decimal(1))]
    assert body["amount_due"] == 2 * 3_300
    assert body["pending_amount"] == 3_300
    assert body["reserved_until"] is not None


def test_only_members_can_add(client, scenario, make_user):
    order = _priced_order(client, scenario)

    assert _add(client, order["id"], make_user(), 1).status_code == 403
