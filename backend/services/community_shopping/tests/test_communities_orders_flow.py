"""Flujo completo Communities + Orders con la implementación REAL de membresías.

(Los tests de test_orders.py usan un Communities simulado; aquí no.)
"""

import pytest

from tests.conftest import API


@pytest.fixture()
def api(users_mocked_client):
    return users_mocked_client


def test_orders_follow_real_community_membership(api, make_user):
    admin, creator, member, outsider = (make_user() for _ in range(4))

    community = api.post(
        f"{API}/communities/",
        json={"name": "Torre Norte", "location": "Centro", "created_by": str(admin)},
    ).json()
    for user in (creator, member):
        added = api.post(
            f"{API}/communities/{community['id']}/members",
            json={"user_id": str(user), "acting_user_id": str(admin)},
        )
        assert added.status_code == 201

    order_body = {
        "community_id": community["id"],
        "created_by": str(creator),
        "title": "Compra de arroz",
        "goal_amount": "10",
        "unit": "KG",
    }

    # Quien no es miembro no puede crear pedidos...
    assert api.post(f"{API}/orders", json={**order_body, "created_by": str(outsider)}).status_code == 403

    # ...un miembro sí.
    order = api.post(f"{API}/orders", json=order_body)
    assert order.status_code == 201
    order_id = order.json()["id"]

    listing = api.get(f"{API}/communities/{community['id']}/orders").json()
    assert [o["id"] for o in listing] == [order_id]

    # Participación: solo miembros.
    join = lambda user, qty: api.post(
        f"{API}/orders/{order_id}/participants",
        json={"user_id": str(user), "quantity": qty},
    )
    assert join(outsider, "1").status_code == 403
    assert join(member, "4").status_code == 201

    # Cambio de estado: el creador o un ADMIN; un miembro corriente no.
    def set_status(user, status):
        return api.patch(
            f"{API}/orders/{order_id}/status",
            json={"user_id": str(user), "status": status},
        )

    assert set_status(member, "CLOSED").status_code == 403
    assert set_status(admin, "CLOSED").status_code == 200    # ADMIN que no creó el pedido

    # Cerrado: ya no se participa.
    assert join(creator, "1").status_code == 409


def test_creator_who_is_the_community_admin_can_run_the_whole_flow(api, make_user):
    admin = make_user()
    community = api.post(
        f"{API}/communities/",
        json={"name": "Solo yo", "location": "Centro", "created_by": str(admin)},
    ).json()

    order = api.post(
        f"{API}/orders",
        json={
            "community_id": community["id"],
            "created_by": str(admin),
            "title": "Pedido",
            "goal_amount": "5",
            "unit": "UNIT",
        },
    )

    assert order.status_code == 201
    joined = api.post(
        f"{API}/orders/{order.json()['id']}/participants",
        json={"user_id": str(admin), "quantity": "5"},
    )
    assert joined.status_code == 201


def test_order_with_multiple_opaque_product_references_and_per_product_limits(api, make_user):
    admin, member = make_user(), make_user()
    community = api.post(
        f"{API}/communities/",
        json={"name": "Compra de prueba", "location": "Concepción", "created_by": str(admin)},
    ).json()
    api.post(
        f"{API}/communities/{community['id']}/members",
        json={"user_id": str(member), "acting_user_id": str(admin)},
    )

    # Estos IDs no existen en ningún servicio: Orders solo los conserva como referencias.
    order_response = api.post(
        f"{API}/orders",
        json={
            "community_id": community["id"],
            "created_by": str(admin),
            "title": "Canasta comunitaria",
            "items": [
                {"product_id": "prod-demo-001", "goal_amount": "10", "unit": "KG"},
                {"product_id": "prod-demo-002", "goal_amount": "5", "unit": "L"},
            ],
        },
    )
    assert order_response.status_code == 201, order_response.text
    order = order_response.json()
    assert [item["product_id"] for item in order["items"]] == ["prod-demo-001", "prod-demo-002"]

    joined = api.post(
        f"{API}/orders/{order['id']}/participants",
        json={
            "user_id": str(member),
            "items": [
                {"product_id": "prod-demo-001", "quantity": "4"},
                {"product_id": "prod-demo-002", "quantity": "2"},
            ],
        },
    )
    assert joined.status_code == 201, joined.text
    assert len(joined.json()["item_quantities"]) == 2

    exceeds_only_arroz = api.post(
        f"{API}/orders/{order['id']}/participants",
        json={"user_id": str(admin), "items": [{"product_id": "prod-demo-001", "quantity": "7"}]},
    )
    # El límite se comprueba por producto (4 + 7 > 10), aunque el pedido tenga más líneas.
    assert exceeds_only_arroz.status_code == 409
