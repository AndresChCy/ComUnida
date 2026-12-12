"""Del pedido a la compra: solicitudes de compra que Suppliers gestiona y envía al proveedor.

Orders solo aporta la referencia lógica (`source_order_id`): los precios, el total
y el estado de la solicitud viven en Suppliers.
"""

from uuid import UUID, uuid4

import pytest

from app.modules.communities.public import CommunityRole
from app.shared.exceptions import ExternalServiceError
from tests.conftest import API, future_closing


@pytest.fixture()
def scenario(make_user, make_community, fake_suppliers):
    creator, member = make_user(), make_user()
    community_id = make_community(
        members=[(creator, CommunityRole.MEMBER), (member, CommunityRole.MEMBER)]
    )
    # Dos proveedores: arroz (10 o 100 bolsas) y aceite (12 botellas).
    rice = fake_suppliers.add_product(
        "Arroz grado 1",
        offers=((10, "bolsa", "1", "kg", "8000"), (100, "bolsa", "1", "kg", "72000")),
    )
    oil = fake_suppliers.add_product(
        "Aceite de maravilla", supplier_name="Distribuidora Norte",
        offers=((12, "botella", "1", "L", "15000"),),
    )

    return {"creator": creator, "member": member, "community_id": community_id, "rice": rice, "oil": oil}


def _order(client, scenario, *products, close=True):
    response = client.post(
        f"{API}/orders",
        json={
            "community_id": str(scenario["community_id"]),
            "created_by": str(scenario["creator"]),
            "title": "Compra comunitaria",
            "items": [{"product_id": str(p.id), "goal_amount": "10", "unit": "KG"} for p in products],
            "closing_at": future_closing(),
        },
    )
    assert response.status_code == 201, response.text
    order = response.json()

    if close:
        closed = client.patch(
            f"{API}/orders/{order['id']}/status",
            json={"user_id": str(scenario["creator"]), "status": "CLOSED"},
        )
        assert closed.status_code == 200, closed.text

    return order


def _line(product, lots=1, offer_index=0):
    return {
        "product_id": str(product.id),
        "lot_offer_id": str(product.offers[offer_index].id),
        "number_of_lots": lots,
    }


def _body(scenario, *lines, user=None, **overrides):
    body = {
        "user_id": str(user or scenario["creator"]),
        "delivery_address": "Av. Los Carrera 1234, Concepción",
        "contact_email": "compras@comunidad.cl",
        "items": list(lines),
    }
    body.update(overrides)

    return body


def _create(client, order, body):
    return client.post(f"{API}/orders/{order['id']}/purchase-requests", json=body)


# ---------------------------------------------------------------- creación

def test_creates_a_purchase_request_linked_to_the_order(client, scenario, fake_suppliers):
    order = _order(client, scenario, scenario["rice"])

    response = _create(client, order, _body(scenario, _line(scenario["rice"], 3), _line(scenario["rice"], 2, 1)))

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_order_id"] == order["id"]                  # referencia lógica al pedido
    assert body["supplier_id"] == str(scenario["rice"].supplier.id)
    assert body["status"] == "DRAFT"
    assert body["total_price"] == "168000.00"                      # calculado por Suppliers: 3 x 8.000 + 2 x 72.000
    assert {(i["number_of_lots"], i["unit_price"], i["subtotal"]) for i in body["items"]} == {
        (3, "8000.00", "24000.00"), (2, "72000.00", "144000.00")}
    assert body["items"][0]["unit_content"] == "1.000"
    assert body["sent_at"] is None


def test_the_request_is_listed_under_its_order(client, scenario):
    order = _order(client, scenario, scenario["rice"])
    other = _order(client, scenario, scenario["rice"])
    created = _create(client, order, _body(scenario, _line(scenario["rice"]))).json()

    listed = client.get(f"{API}/orders/{order['id']}/purchase-requests")

    assert listed.status_code == 200
    assert [r["id"] for r in listed.json()] == [created["id"]]
    assert client.get(f"{API}/orders/{other['id']}/purchase-requests").json() == []
    assert client.get(f"{API}/orders/{uuid4()}/purchase-requests").status_code == 404


def test_one_request_per_supplier_for_orders_with_several_suppliers(client, scenario):
    order = _order(client, scenario, scenario["rice"], scenario["oil"])

    mixed = _create(client, order, _body(scenario, _line(scenario["rice"]), _line(scenario["oil"])))
    rice = _create(client, order, _body(scenario, _line(scenario["rice"])))
    oil = _create(client, order, _body(scenario, _line(scenario["oil"], 2)))

    assert mixed.status_code == 422
    assert "same supplier" in mixed.json()["detail"]
    assert rice.status_code == oil.status_code == 201
    assert rice.json()["supplier_id"] != oil.json()["supplier_id"]
    assert len(client.get(f"{API}/orders/{order['id']}/purchase-requests").json()) == 2


def test_a_second_active_request_for_the_same_supplier_is_blocked(client, scenario, fake_suppliers):
    order = _order(client, scenario, scenario["rice"])
    body = _body(scenario, _line(scenario["rice"]))
    first = _create(client, order, body)

    duplicate = _create(client, order, body)

    assert duplicate.status_code == 409
    assert "active purchase request" in duplicate.json()["detail"]

    # Cancelada (o rechazada) por Suppliers, el pedido queda libre para volver a pedir.
    fake_suppliers.set_status(UUID(first.json()["id"]), "CANCELLED")
    assert _create(client, order, body).status_code == 201


# ------------------------------------------------------------- validaciones

def test_only_closed_orders_can_request_a_purchase(client, scenario):
    order = _order(client, scenario, scenario["rice"], close=False)

    response = _create(client, order, _body(scenario, _line(scenario["rice"])))

    assert response.status_code == 409
    assert "closed" in response.json()["detail"]


def test_only_the_creator_or_a_community_admin_can_request(client, scenario):
    order = _order(client, scenario, scenario["rice"])

    response = _create(client, order, _body(scenario, _line(scenario["rice"]), user=scenario["member"]))

    assert response.status_code == 403


def test_unknown_user_and_unknown_order(client, scenario):
    order = _order(client, scenario, scenario["rice"])

    assert _create(client, order, _body(scenario, _line(scenario["rice"]), user=uuid4())).status_code == 404
    assert client.post(
        f"{API}/orders/{uuid4()}/purchase-requests", json=_body(scenario, _line(scenario["rice"]))
    ).status_code == 404


def test_a_product_that_is_not_part_of_the_order_is_rejected(client, scenario):
    order = _order(client, scenario, scenario["rice"])

    response = _create(client, order, _body(scenario, _line(scenario["oil"])))

    assert response.status_code == 422
    assert "not part of the order" in response.json()["detail"]


def test_a_lot_offer_of_another_product_is_404(client, scenario):
    order = _order(client, scenario, scenario["rice"])
    wrong = {"product_id": str(scenario["rice"].id), "lot_offer_id": str(scenario["oil"].offers[0].id), "number_of_lots": 1}

    assert _create(client, order, _body(scenario, wrong)).status_code == 404


def test_orders_without_catalog_products_cannot_request_purchases(client, scenario):
    order = client.post(
        f"{API}/orders",
        json={"community_id": str(scenario["community_id"]), "created_by": str(scenario["creator"]),
              "title": "Legado", "goal_amount": "10", "unit": "KG", "closing_at": future_closing()},
    ).json()
    client.patch(f"{API}/orders/{order['id']}/status", json={"user_id": str(scenario["creator"]), "status": "CLOSED"})

    response = _create(client, order, _body(scenario, _line(scenario["rice"])))

    assert response.status_code == 422
    assert "no catalog products" in response.json()["detail"]


def test_the_client_cannot_send_prices(client, scenario):
    order = _order(client, scenario, scenario["rice"])
    line = {**_line(scenario["rice"]), "unit_price": "1"}

    assert _create(client, order, _body(scenario, line)).status_code == 422
    assert _create(client, order, _body(scenario, _line(scenario["rice"]), total_price="1")).status_code == 422


@pytest.mark.parametrize("override", [
    {"items": []},
    {"delivery_address": ""},
    {"contact_email": "x"},
])
def test_schema_validation(client, scenario, override):
    order = _order(client, scenario, scenario["rice"])

    assert _create(client, order, _body(scenario, _line(scenario["rice"]), **override)).status_code == 422


def test_zero_lots_is_rejected(client, scenario):
    order = _order(client, scenario, scenario["rice"])

    assert _create(client, order, _body(scenario, _line(scenario["rice"], 0))).status_code == 422


# ------------------------------------------------------------------- envío

def _created(client, scenario):
    order = _order(client, scenario, scenario["rice"])
    request = _create(client, order, _body(scenario, _line(scenario["rice"], 2))).json()

    return order, request


def _send(client, order, request, user):
    return client.post(
        f"{API}/orders/{order['id']}/purchase-requests/{request['id']}/send",
        json={"user_id": str(user)},
    )


def test_sending_is_idempotent_and_delegated_to_suppliers(client, scenario, fake_suppliers):
    order, request = _created(client, scenario)

    first = _send(client, order, request, scenario["creator"])
    again = _send(client, order, request, scenario["creator"])

    assert first.status_code == again.status_code == 200
    assert first.json()["status"] == again.json()["status"] == "SENT"
    assert first.json()["sent_at"] is not None


def test_only_the_creator_or_an_admin_can_send(client, scenario):
    order, request = _created(client, scenario)

    assert _send(client, order, request, scenario["member"]).status_code == 403
    assert _send(client, order, request, uuid4()).status_code == 404


def test_a_request_of_another_order_cannot_be_sent_through_this_one(client, scenario):
    first, request = _created(client, scenario)
    other = _order(client, scenario, scenario["rice"])

    response = _send(client, other, request, scenario["creator"])

    assert response.status_code == 404
    assert "not found for this order" in response.json()["detail"]
    assert client.post(
        f"{API}/orders/{first['id']}/purchase-requests/{uuid4()}/send", json={"user_id": str(scenario["creator"])}
    ).status_code == 404


def test_a_cancelled_order_cannot_send(client, scenario):
    order, request = _created(client, scenario)
    client.patch(f"{API}/orders/{order['id']}/status", json={"user_id": str(scenario["creator"]), "status": "CANCELLED"})

    assert _send(client, order, request, scenario["creator"]).status_code == 409


def test_an_email_failure_at_suppliers_is_503_and_can_be_retried(client, scenario, fake_suppliers):
    order, request = _created(client, scenario)
    fake_suppliers.send_error = ExternalServiceError("Could not send the purchase request to the supplier; try again later")

    failed = _send(client, order, request, scenario["creator"])

    assert failed.status_code == 503
    assert "try again later" in failed.json()["detail"]

    fake_suppliers.send_error = None
    assert _send(client, order, request, scenario["creator"]).json()["status"] == "SENT"


def test_suppliers_down_is_503_everywhere(client, scenario, fake_suppliers):
    order, request = _created(client, scenario)
    fake_suppliers.error = ExternalServiceError("The suppliers service is not available")

    assert _create(client, order, _body(scenario, _line(scenario["rice"]))).status_code == 503
    assert client.get(f"{API}/orders/{order['id']}/purchase-requests").status_code == 503
    assert _send(client, order, request, scenario["creator"]).status_code == 503
