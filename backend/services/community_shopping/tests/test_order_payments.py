"""Cobro de participaciones: precio por unidad, monto a pagar, reserva y API interna de pagos."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.modules.communities.public import CommunityRole
from app.modules.orders.pricing import amount_due, best_offer, unit_price
from app.shared.config import get_settings
from tests.conftest import API, future_closing

TOKEN = "token-interno-de-prueba-0123456789"


def offer(quantity=10, content="1", content_unit="kg", price="8000", currency="CLP"):
    return SimpleNamespace(
        id=uuid4(),
        quantity=quantity,
        unit_content=Decimal(content) if content is not None else None,
        content_unit=content_unit,
        total_price=Decimal(price),
        currency=currency,
    )


# ----------------------------------------------------------------------- pricing puro

def test_unit_price_adds_shipping_per_lot_and_rounds_up():
    # Lote de 10 kg a $8.000 + 10 % de envío = $8.800 → $880 por kg.
    assert unit_price(offer(), "KG", 1000) == 880
    # 8.000 + 10 % = 8.800 / 3 unidades = 2.933,33 → hacia arriba.
    assert unit_price(offer(quantity=3, price="8000"), "UNIT", 1000) == 2934


def test_unit_price_converts_content_units():
    bag = offer(quantity=10, content="500", content_unit="g", price="5000")   # 5 kg por lote
    assert unit_price(bag, "KG", 0) == 1000
    assert unit_price(bag, "G", 0) == 1                                       # 5000 / 5000 g


def test_unit_price_is_none_when_the_offer_cannot_be_charged():
    assert unit_price(offer(currency="USD"), "KG", 1000) is None              # solo CLP
    assert unit_price(offer(content=None, content_unit=None), "KG", 1000) is None
    assert unit_price(offer(content_unit="kg"), "L", 1000) is None            # unidades incompatibles
    assert unit_price(offer(price="0"), "KG", 1000) is None


def test_best_offer_picks_the_cheapest_per_unit():
    small = offer(quantity=10, price="8000")
    big = offer(quantity=100, price="70000")
    chosen, price = best_offer([small, big], "KG", 0)

    assert chosen is big and price == 700
    assert best_offer([offer(currency="USD")], "KG", 0) is None


def test_amount_due_rounds_each_line_up():
    quantities = {"a": Decimal("1.500"), "b": Decimal("2")}
    assert amount_due(quantities, {"a": 880, "b": 100}) == 1320 + 200


# ------------------------------------------------------------------- flujo por HTTP

@pytest.fixture()
def scenario(make_user, make_community, fake_suppliers):
    creator, member, outsider = (make_user() for _ in range(3))
    community_id = make_community(
        members=[(creator, CommunityRole.MEMBER), (member, CommunityRole.MEMBER)]
    )
    product = fake_suppliers.add_product()   # lote de 10 bolsas de 1 kg a $8.000

    return {
        "creator": creator, "member": member, "outsider": outsider,
        "community_id": community_id, "product": product,
    }


def _order(client, scenario, *, goal="100", **overrides):
    body = {
        "community_id": str(scenario["community_id"]),
        "created_by": str(scenario["creator"]),
        "title": "Compra comunitaria",
        "items": [{"product_id": str(scenario["product"].id), "goal_amount": goal, "unit": "KG"}],
        "closing_at": future_closing(),
    }
    body.update(overrides)
    response = client.post(f"{API}/orders", json=body)
    assert response.status_code == 201, response.text

    return response.json()


def _join(client, order, user, quantity="3"):
    product_id = order["items"][0]["product_id"]

    return client.post(
        f"{API}/orders/{order['id']}/participants",
        json={"user_id": str(user), "items": [{"product_id": product_id, "quantity": quantity}]},
    )


def test_order_items_keep_a_price_snapshot(client, scenario):
    order = _order(client, scenario)
    item = order["items"][0]

    assert item["unit_price"] == 880
    assert item["lot_offer_id"] == str(scenario["product"].offers[0].id)


def test_joining_computes_the_amount_to_pay(client, scenario):
    order = _order(client, scenario)
    response = _join(client, order, scenario["member"], quantity="2.5")

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["amount_due"] == 2200            # 2,5 kg × $880
    assert body["amount_paid"] == 0
    assert body["payment_status"] == "PENDING"
    assert body["reserved_until"] is None        # RESERVATION_MINUTES=0 por defecto


def test_order_without_chargeable_offer_has_no_price(client, make_user, make_community, fake_suppliers):
    creator = make_user()
    community_id = make_community(members=[(creator, CommunityRole.MEMBER)])
    usd = fake_suppliers.add_product("Importado")
    offers = [o.__class__(**{**o.__dict__, "currency": "USD"}) for o in usd.offers]
    fake_suppliers.products[usd.id] = usd.__class__(**{**usd.__dict__, "offers": offers})

    created = client.post(f"{API}/orders", json={
        "community_id": str(community_id), "created_by": str(creator), "title": "USD",
        "items": [{"product_id": str(usd.id), "goal_amount": "10", "unit": "KG"}],
        "closing_at": future_closing(),
    })
    order = created.json()
    joined = _join(client, order, creator, quantity="1")

    assert order["items"][0]["unit_price"] is None
    assert joined.status_code == 201
    assert joined.json()["amount_due"] is None


@pytest.fixture()
def internal(monkeypatch):
    monkeypatch.setenv("INTERNAL_API_TOKEN", TOKEN)
    get_settings.cache_clear()
    yield {"X-Internal-Token": TOKEN}
    get_settings.cache_clear()


def _prepare(client, order, user, headers):
    return client.post(
        f"/internal/v1/orders/{order['id']}/payments/prepare",
        json={"user_id": str(user)},
        headers=headers,
    )


def _settle(client, order, user, amount, approved, headers):
    return client.post(
        f"/internal/v1/orders/{order['id']}/payments/settle",
        json={"user_id": str(user), "amount": amount, "approved": approved},
        headers=headers,
    )


def _participant(client, order, user):
    rows = client.get(f"{API}/orders/{order['id']}/participants").json()

    return next(row for row in rows if row["user_id"] == str(user))


def test_internal_api_requires_the_shared_token(client, scenario, internal, monkeypatch):
    order = _order(client, scenario)
    _join(client, order, scenario["member"])

    assert _prepare(client, order, scenario["member"], {}).status_code == 401
    assert _prepare(client, order, scenario["member"], {"X-Internal-Token": "otro"}).status_code == 401

    monkeypatch.delenv("INTERNAL_API_TOKEN")
    get_settings.cache_clear()
    assert _prepare(client, order, scenario["member"], internal).status_code == 503   # deshabilitada


def test_internal_routes_are_not_part_of_the_public_contract(client):
    assert not any(path.startswith("/internal") for path in client.get("/openapi.json").json()["paths"])


def test_prepare_returns_the_amount_and_holds_the_units(client, scenario, internal):
    order = _order(client, scenario)
    _join(client, order, scenario["member"], quantity="2")

    response = _prepare(client, order, scenario["member"], internal)

    assert response.status_code == 200, response.text
    assert response.json()["amount"] == 1760
    assert response.json()["user_id"] == str(scenario["member"])
    assert _participant(client, order, scenario["member"])["reserved_until"] is not None


def test_prepare_errors(client, scenario, internal):
    order = _order(client, scenario)

    assert _prepare(client, order, scenario["member"], internal).status_code == 404     # no participa
    _join(client, order, scenario["member"])
    assert _prepare(client, order, scenario["outsider"], internal).status_code == 403   # no es miembro
    assert _prepare(client, {"id": uuid4()}, scenario["member"], internal).status_code == 404

    client.patch(f"{API}/orders/{order['id']}/status", json={"user_id": str(scenario["creator"]), "status": "CLOSED"})
    assert _prepare(client, order, scenario["member"], internal).status_code == 409     # pedido cerrado


def test_prepare_without_price_is_a_business_error(client, make_user, make_community, fake_suppliers, internal):
    creator = make_user()
    community_id = make_community(members=[(creator, CommunityRole.MEMBER)])
    product = fake_suppliers.add_product()

    order = client.post(f"{API}/orders", json={
        "community_id": str(community_id), "created_by": str(creator), "title": "Sin precio",
        "items": [{"product_id": str(product.id), "goal_amount": "10", "unit": "KG"}],
        "closing_at": future_closing(),
    }).json()
    joined = _join(client, order, creator, quantity="1")
    assert joined.status_code == 201

    # Un pedido anterior a esta versión no tiene `unit_price` en sus líneas.
    from app.dependencies import get_order_service  # noqa: F401  (el servicio ya está compuesto)
    from app.main import app
    from app.shared.database import get_db

    db = next(app.dependency_overrides[get_db]())
    from app.modules.orders.models.order_participant import OrderParticipant
    participant = db.query(OrderParticipant).one()
    participant.amount_due = None
    db.commit()
    db.close()

    assert _prepare(client, order, creator, internal).status_code == 422


def test_settle_approved_marks_the_participation_as_paid(client, scenario, internal):
    order = _order(client, scenario)
    _join(client, order, scenario["member"], quantity="2")
    amount = _prepare(client, order, scenario["member"], internal).json()["amount"]

    assert _settle(client, order, scenario["member"], amount, True, internal).status_code == 204

    participant = _participant(client, order, scenario["member"])
    assert participant["payment_status"] == "CAPTURED"
    assert participant["amount_paid"] == amount
    assert participant["reserved_until"] is None

    # Repetir el aviso (reintento del servicio de pagos) no suma dos veces.
    _settle(client, order, scenario["member"], amount, True, internal)
    assert _participant(client, order, scenario["member"])["amount_paid"] == amount
    # Ya pagó todo: no hay nada más que cobrar y no puede retirarse.
    assert _prepare(client, order, scenario["member"], internal).status_code == 409
    assert client.delete(f"{API}/orders/{order['id']}/participants/{scenario['member']}").status_code == 409


def test_settle_rejected_keeps_the_reservation_to_retry(client, scenario, internal):
    order = _order(client, scenario)
    _join(client, order, scenario["member"], quantity="2")
    amount = _prepare(client, order, scenario["member"], internal).json()["amount"]

    assert _settle(client, order, scenario["member"], amount, False, internal).status_code == 204

    participant = _participant(client, order, scenario["member"])
    assert participant["payment_status"] == "PENDING"
    assert participant["amount_paid"] == 0
    assert _prepare(client, order, scenario["member"], internal).status_code == 200      # puede reintentar


def test_settle_unknown_participation_is_a_no_op(client, scenario, internal):
    order = _order(client, scenario)

    assert _settle(client, order, scenario["member"], 100, True, internal).status_code == 204
    assert _settle(client, {"id": uuid4()}, scenario["member"], 100, True, internal).status_code == 204


def test_expired_reservation_frees_the_units_and_allows_rejoining(client, scenario, session_factory, internal):
    from app.modules.orders.models.order_participant import OrderParticipant

    order = _order(client, scenario, goal="3")
    assert _join(client, order, scenario["member"], quantity="3").status_code == 201
    assert _join(client, order, scenario["creator"], quantity="1").status_code == 409     # sin cupo

    with session_factory() as db:
        db.query(OrderParticipant).update(
            {OrderParticipant.reserved_until: datetime.now(timezone.utc) - timedelta(minutes=1)}
        )
        db.commit()

    # La reserva vencida ya no ocupa unidades…
    assert _join(client, order, scenario["creator"], quantity="3").status_code == 201
    # …ni deja pagar a quien la perdió.
    assert _prepare(client, order, scenario["member"], internal).status_code == 409
    # Y quien la perdió puede volver a unirse si queda cupo (aquí no: lo tomó el otro).
    assert _join(client, order, scenario["member"], quantity="1").status_code == 409


# ----------------------------------------------- meta prefijada: el lote elegido (lot_offer_id)

@pytest.fixture()
def two_lots(scenario, fake_suppliers):
    # Lote A: 10 kg a $8.000 → $880/kg con envío. Lote B: 20 kg a $14.000 → $770/kg (el más barato).
    product = fake_suppliers.add_product(
        "Arroz por lotes",
        offers=((10, "bolsa", "1", "kg", "8000"), (20, "bolsa", "1", "kg", "14000")),
    )
    return {**scenario, "product": product, "small": product.offers[0], "big": product.offers[1]}


def _order_with_lot(client, scenario, lot, goal):
    return client.post(f"{API}/orders", json={
        "community_id": str(scenario["community_id"]),
        "created_by": str(scenario["creator"]),
        "title": "Compra comunitaria",
        "items": [{
            "product_id": str(scenario["product"].id), "goal_amount": goal, "unit": "KG",
            "lot_offer_id": str(lot.id),
        }],
        "closing_at": future_closing(),
    })


def test_chosen_lot_sets_the_price_even_if_it_is_not_the_cheapest(client, two_lots):
    response = _order_with_lot(client, two_lots, two_lots["small"], "10")

    assert response.status_code == 201, response.text
    item = response.json()["items"][0]
    assert item["lot_offer_id"] == str(two_lots["small"].id)
    assert item["unit_price"] == 880


def test_without_a_chosen_lot_the_cheapest_per_unit_is_used(client, two_lots):
    response = client.post(f"{API}/orders", json={
        "community_id": str(two_lots["community_id"]), "created_by": str(two_lots["creator"]),
        "title": "Sin lote",
        "items": [{"product_id": str(two_lots["product"].id), "goal_amount": "50", "unit": "KG"}],
        "closing_at": future_closing(),
    })

    assert response.status_code == 201, response.text
    assert response.json()["items"][0]["lot_offer_id"] == str(two_lots["big"].id)
    assert response.json()["items"][0]["unit_price"] == 770


def test_goal_must_match_the_chosen_lot(client, two_lots):
    response = _order_with_lot(client, two_lots, two_lots["big"], "10")   # el lote B trae 20 kg

    assert response.status_code == 422, response.text


def test_unknown_lot_is_not_found(client, two_lots):
    other = SimpleNamespace(id=uuid4())

    assert _order_with_lot(client, two_lots, other, "10").status_code == 404


# ------------------------------------- cierre automático: meta completa y todos pagaron

def _pay(client, order, user, internal):
    amount = _prepare(client, order, user, internal).json()["amount"]
    assert _settle(client, order, user, amount, True, internal).status_code == 204


def _status(client, order):
    return client.get(f"{API}/orders/{order['id']}").json()["status"]


def test_order_stays_open_until_the_goal_is_complete(client, scenario, internal):
    order = _order(client, scenario, goal="10")
    assert _join(client, order, scenario["member"], quantity="4").status_code == 201

    _pay(client, order, scenario["member"], internal)

    assert _status(client, order) == "OPEN"          # pagó todo lo reservado, pero falta meta


def test_full_goal_waits_for_everyone_to_pay_then_closes(client, scenario, internal):
    order = _order(client, scenario, goal="10")
    assert _join(client, order, scenario["member"], quantity="4").status_code == 201
    assert _join(client, order, scenario["creator"], quantity="6").status_code == 201

    # Meta llena: nadie más puede sumarse, pero el pedido sigue abierto mientras falten pagos.
    assert _join(client, order, scenario["outsider"], quantity="1").status_code in (403, 409)

    _pay(client, order, scenario["member"], internal)
    assert _status(client, order) == "OPEN"

    _pay(client, order, scenario["creator"], internal)
    assert _status(client, order) == "CLOSED"


def test_leaving_before_paying_keeps_the_order_open(client, scenario, internal):
    order = _order(client, scenario, goal="10")
    _join(client, order, scenario["member"], quantity="4")
    _join(client, order, scenario["creator"], quantity="6")
    _pay(client, order, scenario["member"], internal)

    left = client.delete(f"{API}/orders/{order['id']}/participants/{scenario['creator']}")
    assert left.status_code in (200, 204), left.text

    assert _status(client, order) == "OPEN"          # la meta ya no está completa
