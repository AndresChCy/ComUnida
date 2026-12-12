from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.communities.public import CommunityRole
from app.modules.orders.services import order_service
from tests.conftest import API, future_closing


def _tomorrow() -> str:
    return (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()


@pytest.fixture()
def scenario(make_user, make_community):
    """Una comunidad con creador y dos miembros más; además un ajeno."""
    creator, member, member2, outsider = (make_user() for _ in range(4))
    community_id = make_community(
        members=[
            (creator, CommunityRole.MEMBER),
            (member, CommunityRole.MEMBER),
            (member2, CommunityRole.MEMBER),
        ]
    )

    return {
        "creator": creator,
        "member": member,
        "member2": member2,
        "outsider": outsider,
        "community_id": community_id,
    }


def _create_order(client, scenario, **overrides):
    body = {
        "community_id": str(scenario["community_id"]),
        "created_by": str(scenario["creator"]),
        "title": "Compra de arroz",
        "goal_amount": "10",
        "unit": "KG",
        "closing_at": future_closing(),
    }
    body.update(overrides)

    return client.post(f"{API}/orders", json=body)


def _join(client, order_id, user_id, quantity="1"):
    return client.post(
        f"{API}/orders/{order_id}/participants",
        json={"user_id": str(user_id), "quantity": str(quantity)},
    )


# ----------------------------------------------------------------- creación

def test_member_can_create_order(client, scenario):
    response = _create_order(client, scenario, closing_at=_tomorrow())

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "OPEN"
    assert body["created_by"] == str(scenario["creator"])
    assert body["goal_amount"] == "10.000"   # formato fijo del contrato
    assert body["unit"] == "KG"


def test_non_member_cannot_create_order(client, scenario):
    response = _create_order(client, scenario, created_by=str(scenario["outsider"]))

    assert response.status_code == 403


def test_order_requires_existing_community(client, scenario):
    response = _create_order(client, scenario, community_id=str(uuid4()))

    assert response.status_code == 404


def test_order_requires_known_user(client, scenario):
    # Un id que el servicio Users (mock) no conoce.
    assert _create_order(client, scenario, created_by=str(uuid4())).status_code == 404


def test_order_rejects_inactive_user(client, scenario, make_user):
    inactive = make_user(active=False)

    assert _create_order(client, scenario, created_by=str(inactive)).status_code == 404


@pytest.mark.parametrize(
    "overrides",
    [
        {"goal_amount": "0"},
        {"goal_amount": "-5"},
        {"goal_amount": "1.2345"},         # más de 3 decimales
        {"unit": "BOXES"},                  # unidad fuera del catálogo
        {"title": "   "},
    ],
)
def test_invalid_order_payload_is_rejected(client, scenario, overrides):
    assert _create_order(client, scenario, **overrides).status_code == 422


def test_goal_and_unit_are_required(client, scenario):
    body = {
        "community_id": str(scenario["community_id"]),
        "created_by": str(scenario["creator"]),
        "title": "Sin meta",
    }

    assert client.post(f"{API}/orders", json=body).status_code == 422


def test_closing_at_must_be_in_the_future(client, scenario):
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()

    assert _create_order(client, scenario, closing_at=past).status_code == 422


def test_closing_at_must_include_timezone(client, scenario):
    naive = (datetime.now() + timedelta(days=1)).replace(tzinfo=None).isoformat()

    assert _create_order(client, scenario, closing_at=naive).status_code == 422


def test_get_and_list_orders(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]

    assert client.get(f"{API}/orders/{order_id}").status_code == 200
    assert client.get(f"{API}/orders/{uuid4()}").status_code == 404

    listing = client.get(f"{API}/communities/{scenario['community_id']}/orders")
    assert [o["id"] for o in listing.json()] == [order_id]

    assert client.get(f"{API}/communities/{uuid4()}/orders").status_code == 404


# ------------------------------------------------------------ participación

def test_member_can_join_order_with_quantity(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]

    response = _join(client, order_id, scenario["member"], quantity="2.5")

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "ACTIVE"
    assert Decimal(body["quantity"]) == Decimal("2.5")

    participants = client.get(f"{API}/orders/{order_id}/participants").json()
    assert [p["user_id"] for p in participants] == [str(scenario["member"])]


def test_non_member_cannot_join_order(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]

    assert _join(client, order_id, scenario["outsider"]).status_code == 403


def test_duplicate_participation_is_rejected(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]

    assert _join(client, order_id, scenario["member"]).status_code == 201
    assert _join(client, order_id, scenario["member"]).status_code == 409


@pytest.mark.parametrize("quantity", ["0", "-1", "1.2345"])
def test_invalid_quantity_is_rejected(client, scenario, quantity):
    order_id = _create_order(client, scenario).json()["id"]

    assert _join(client, order_id, scenario["member"], quantity).status_code == 422


def test_quantity_is_required(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]

    response = client.post(
        f"{API}/orders/{order_id}/participants",
        json={"user_id": str(scenario["member"])},
    )

    assert response.status_code == 422


def test_cannot_join_closed_order(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]
    closed = client.patch(
        f"{API}/orders/{order_id}/status",
        json={"user_id": str(scenario["creator"]), "status": "CLOSED"},
    )
    assert closed.status_code == 200

    assert _join(client, order_id, scenario["member"]).status_code == 409


def test_cannot_join_after_closing_date(client, scenario, monkeypatch):
    order_id = _create_order(client, scenario, closing_at=_tomorrow()).json()["id"]

    in_two_days = datetime.now(timezone.utc) + timedelta(days=2)
    monkeypatch.setattr(order_service, "_now", lambda: in_two_days)

    assert _join(client, order_id, scenario["member"]).status_code == 409


def test_join_unknown_order_returns_404(client, scenario):
    assert _join(client, uuid4(), scenario["member"]).status_code == 404


def test_join_requires_known_user(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]

    assert _join(client, order_id, uuid4()).status_code == 404


# -------------------------------------------------- suma de cantidades / meta

def test_sum_of_quantities_cannot_exceed_goal(client, scenario):
    order_id = _create_order(client, scenario, goal_amount="10").json()["id"]

    assert _join(client, order_id, scenario["creator"], "6").status_code == 201

    # 6 + 5 = 11 > 10
    over = _join(client, order_id, scenario["member"], "5")
    assert over.status_code == 409
    assert "exceeds" in over.json()["detail"]

    # Rechazada: no dejó rastro, y aún caben 4.
    participants = client.get(f"{API}/orders/{order_id}/participants").json()
    assert len(participants) == 1
    assert _join(client, order_id, scenario["member"], "4").status_code == 201


def test_goal_can_be_reached_exactly_but_not_surpassed(client, scenario):
    order_id = _create_order(client, scenario, goal_amount="10").json()["id"]

    assert _join(client, order_id, scenario["creator"], "6").status_code == 201
    assert _join(client, order_id, scenario["member"], "4").status_code == 201  # = meta

    assert _join(client, order_id, scenario["member2"], "0.001").status_code == 409


def test_single_quantity_larger_than_goal_is_rejected(client, scenario):
    order_id = _create_order(client, scenario, goal_amount="10").json()["id"]

    assert _join(client, order_id, scenario["member"], "10.001").status_code == 409


def test_goals_are_independent_per_order(client, scenario):
    first = _create_order(client, scenario, goal_amount="5").json()["id"]
    second = _create_order(client, scenario, goal_amount="5").json()["id"]

    assert _join(client, first, scenario["member"], "5").status_code == 201
    assert _join(client, second, scenario["member"], "5").status_code == 201


# ------------------------------------------------------------------ retiro

def _leave(client, order_id, user_id):
    return client.delete(f"{API}/orders/{order_id}/participants/{user_id}")


def test_participant_can_withdraw(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]
    _join(client, order_id, scenario["member"], "3")

    response = _leave(client, order_id, scenario["member"])

    assert response.status_code == 200
    assert response.json()["status"] == "WITHDRAWN"
    assert Decimal(response.json()["quantity"]) == Decimal("3")

    # El registro se conserva (historial) con estado WITHDRAWN.
    participants = client.get(f"{API}/orders/{order_id}/participants").json()
    assert [(p["user_id"], p["status"]) for p in participants] == [
        (str(scenario["member"]), "WITHDRAWN")
    ]


def test_withdrawing_frees_the_quantity_for_others(client, scenario):
    order_id = _create_order(client, scenario, goal_amount="10").json()["id"]
    _join(client, order_id, scenario["creator"], "10")

    # Meta completa: nadie más cabe...
    assert _join(client, order_id, scenario["member"], "1").status_code == 409

    # ...hasta que el participante se retira.
    assert _leave(client, order_id, scenario["creator"]).status_code == 200
    assert _join(client, order_id, scenario["member"], "10").status_code == 201


def test_withdrawn_participant_can_rejoin_reusing_the_same_record(client, scenario):
    order_id = _create_order(client, scenario, goal_amount="10").json()["id"]
    first = _join(client, order_id, scenario["member"], "3").json()
    _leave(client, order_id, scenario["member"])

    again = _join(client, order_id, scenario["member"], "7")

    assert again.status_code == 201
    assert again.json()["id"] == first["id"]          # misma fila
    assert again.json()["status"] == "ACTIVE"
    assert Decimal(again.json()["quantity"]) == Decimal("7")

    participants = client.get(f"{API}/orders/{order_id}/participants").json()
    assert len(participants) == 1


def test_rejoining_still_respects_the_goal(client, scenario):
    order_id = _create_order(client, scenario, goal_amount="10").json()["id"]
    _join(client, order_id, scenario["member"], "3")
    _leave(client, order_id, scenario["member"])
    _join(client, order_id, scenario["creator"], "8")

    # Quedan 2: volver con 3 no cabe.
    assert _join(client, order_id, scenario["member"], "3").status_code == 409
    assert _join(client, order_id, scenario["member"], "2").status_code == 201


def test_cannot_withdraw_twice(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]
    _join(client, order_id, scenario["member"])

    assert _leave(client, order_id, scenario["member"]).status_code == 200
    assert _leave(client, order_id, scenario["member"]).status_code == 409


def test_cannot_withdraw_if_not_participating(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]

    assert _leave(client, order_id, scenario["member"]).status_code == 404


def test_withdraw_from_unknown_order_returns_404(client, scenario):
    assert _leave(client, uuid4(), scenario["member"]).status_code == 404


def test_cannot_withdraw_from_closed_order(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]
    _join(client, order_id, scenario["member"], "2")
    _set_status(client, order_id, scenario["creator"], "CLOSED")

    assert _leave(client, order_id, scenario["member"]).status_code == 409


def test_cannot_withdraw_after_closing_date(client, scenario, monkeypatch):
    order_id = _create_order(client, scenario, closing_at=_tomorrow()).json()["id"]
    _join(client, order_id, scenario["member"], "2")

    in_two_days = datetime.now(timezone.utc) + timedelta(days=2)
    monkeypatch.setattr(order_service, "_now", lambda: in_two_days)

    assert _leave(client, order_id, scenario["member"]).status_code == 409


# ------------------------------------------------------------- transiciones

def _set_status(client, order_id, user_id, status):
    return client.patch(
        f"{API}/orders/{order_id}/status",
        json={"user_id": str(user_id), "status": status},
    )


def test_valid_and_invalid_status_transitions(client, scenario):
    order_id = _create_order(client, scenario).json()["id"]
    creator = scenario["creator"]

    assert _set_status(client, order_id, creator, "COMPLETED").status_code == 409  # OPEN -> COMPLETED
    assert _set_status(client, order_id, creator, "CLOSED").status_code == 200
    assert _set_status(client, order_id, creator, "OPEN").status_code == 409       # no se reabre
    assert _set_status(client, order_id, creator, "COMPLETED").status_code == 200
    assert _set_status(client, order_id, creator, "CANCELLED").status_code == 409  # estado final


def test_only_creator_or_admin_can_change_status(
    client, scenario, make_user, fake_communities
):
    order_id = _create_order(client, scenario).json()["id"]

    # Un miembro corriente no puede.
    assert _set_status(client, order_id, scenario["member"], "CLOSED").status_code == 403

    # Un ADMIN de la comunidad sí, aunque no haya creado el pedido.
    admin = make_user()
    fake_communities.add_member(admin, scenario["community_id"], CommunityRole.ADMIN)

    assert _set_status(client, order_id, admin, "CLOSED").status_code == 200


def test_closing_at_is_required(client, scenario):
    body = {
        "community_id": str(scenario["community_id"]), "created_by": str(scenario["creator"]),
        "title": "Sin fecha", "goal_amount": "10", "unit": "KG",
    }

    assert client.post(f"{API}/orders", json=body).status_code == 422


def test_closing_at_cannot_be_more_than_a_week_ahead(client, scenario):
    assert _create_order(client, scenario, closing_at=future_closing(days=8)).status_code == 422
    assert _create_order(client, scenario, closing_at=future_closing(days=6.9)).status_code == 201
