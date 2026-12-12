"""Pedidos: `product_id` es una referencia LÓGICA verificada contra el catálogo de Suppliers.

No hay clave foránea (el catálogo vive en otra base de datos): Orders consulta a
Suppliers por gRPC al crear el pedido y guarda un snapshot mínimo.
"""

import dataclasses

import pytest

from app.modules.communities.public import CommunityRole
from app.shared.config import get_settings
from app.shared.exceptions import ExternalServiceError
from tests.conftest import API, future_closing


@pytest.fixture()
def scenario(make_user, make_community):
    creator, member, outsider = (make_user() for _ in range(3))
    community_id = make_community(
        members=[(creator, CommunityRole.MEMBER), (member, CommunityRole.MEMBER)]
    )

    return {"creator": creator, "member": member, "outsider": outsider, "community_id": community_id}


def _create(client, scenario, *product_ids, goal="10", unit="KG", **overrides):
    body = {
        "community_id": str(scenario["community_id"]),
        "created_by": str(scenario["creator"]),
        "title": "Compra comunitaria",
        "items": [{"product_id": str(pid), "goal_amount": goal, "unit": unit} for pid in product_ids],
        "closing_at": future_closing(),
    }
    body.update(overrides)

    return client.post(f"{API}/orders", json=body)


def test_items_reference_catalog_products_and_keep_a_snapshot(client, scenario, fake_suppliers):
    rice = fake_suppliers.add_product("Arroz grado 1", supplier_name="Mayorista Sur")
    oil = fake_suppliers.add_product("Aceite de maravilla", supplier_name="Distribuidora Norte")

    response = _create(client, scenario, rice.id, oil.id)

    assert response.status_code == 201, response.text
    items = {item["product_id"]: item for item in response.json()["items"]}
    assert items[str(rice.id)]["product_name"] == "Arroz grado 1"
    assert items[str(rice.id)]["supplier_id"] == str(rice.supplier.id)
    assert items[str(oil.id)]["supplier_id"] == str(oil.supplier.id)       # proveedores distintos: permitido
    assert [c for c in fake_suppliers.calls if c[0] == "get_product"] == [
        ("get_product", rice.id), ("get_product", oil.id)
    ]


def test_the_snapshot_is_persisted_and_returned_on_later_reads(client, scenario, fake_suppliers):
    rice = fake_suppliers.add_product("Arroz grado 1")
    order = _create(client, scenario, rice.id).json()
    fake_suppliers.calls.clear()

    fetched = client.get(f"{API}/orders/{order['id']}").json()

    assert fetched["items"][0]["product_name"] == "Arroz grado 1"
    assert fetched["items"][0]["supplier_id"] == str(rice.supplier.id)
    assert fake_suppliers.calls == []                    # leer no consulta a Suppliers


def test_unknown_product_is_404(client, scenario, fake_suppliers):
    from uuid import uuid4

    response = _create(client, scenario, uuid4())

    assert response.status_code == 404
    assert "Product not found in the catalog" in response.json()["detail"]


def test_deactivated_product_is_not_available(client, scenario, fake_suppliers):
    product = fake_suppliers.add_product()
    fake_suppliers.deactivate(product.id)

    assert _create(client, scenario, product.id).status_code == 404


@pytest.mark.parametrize("opaque", ["prod-demo-001", "arroz", "123"])
def test_opaque_ids_are_rejected_when_validation_is_on(client, scenario, opaque):
    response = _create(client, scenario, opaque)

    assert response.status_code == 422
    assert "UUID" in response.json()["detail"]


def test_local_rules_run_before_any_call_to_suppliers(client, scenario, fake_suppliers):
    product = fake_suppliers.add_product()

    outsider = _create(client, scenario, product.id, created_by=str(scenario["outsider"]))

    assert outsider.status_code == 403                       # no es miembro de la comunidad
    assert fake_suppliers.calls == []                        # ni se consultó el catálogo


def test_suppliers_down_is_503_and_nothing_is_created(client, scenario, fake_suppliers):
    product = fake_suppliers.add_product()
    fake_suppliers.error = ExternalServiceError("The suppliers service is not available")

    response = _create(client, scenario, product.id)

    assert response.status_code == 503
    assert response.json() == {"detail": "The suppliers service is not available"}
    listed = client.get(f"{API}/communities/{scenario['community_id']}/orders")
    assert listed.status_code == 200 and listed.json() == []


def test_legacy_single_goal_orders_never_call_suppliers(client, scenario, fake_suppliers):
    response = client.post(
        f"{API}/orders",
        json={
            "community_id": str(scenario["community_id"]),
            "created_by": str(scenario["creator"]),
            "title": "Compra de arroz",
            "goal_amount": "10",
            "unit": "KG",
            "closing_at": future_closing(),
        },
    )

    assert response.status_code == 201
    assert response.json()["items"] == []
    assert fake_suppliers.calls == []


def test_participants_may_only_pick_products_of_the_order(client, scenario, fake_suppliers):
    rice = fake_suppliers.add_product("Arroz grado 1")
    oil = fake_suppliers.add_product("Aceite")
    order = _create(client, scenario, rice.id).json()

    wrong = client.post(
        f"{API}/orders/{order['id']}/participants",
        json={"user_id": str(scenario["member"]), "items": [{"product_id": str(oil.id), "quantity": "1"}]},
    )
    right = client.post(
        f"{API}/orders/{order['id']}/participants",
        json={"user_id": str(scenario["member"]), "items": [{"product_id": str(rice.id), "quantity": "4"}]},
    )

    assert wrong.status_code == 422
    assert right.status_code == 201


def test_transitional_mode_accepts_opaque_ids_without_calling_suppliers(
    client, scenario, fake_suppliers, monkeypatch
):
    monkeypatch.setattr(
        "app.dependencies.get_settings",
        lambda: dataclasses.replace(get_settings(), suppliers_validate_products=False),
    )

    response = _create(client, scenario, "prod-demo-001")

    assert response.status_code == 201
    item = response.json()["items"][0]
    assert item["product_id"] == "prod-demo-001"
    assert item["supplier_id"] is None and item["product_name"] is None
    assert fake_suppliers.calls == []


def test_unconfigured_suppliers_integration_is_501(client, scenario, monkeypatch):
    """Sin SUPPLIERS_JWT_KEY la integración real responde 501 (como Users sin implementar)."""
    from app import dependencies
    from app.dependencies import get_suppliers_client
    from app.main import app

    monkeypatch.setattr(
        "app.dependencies.get_settings",
        lambda: dataclasses.replace(get_settings(), suppliers_jwt_key=None),
    )
    dependencies._remote_suppliers_client.cache_clear()
    app.dependency_overrides.pop(get_suppliers_client, None)

    try:
        response = _create(client, scenario, "00000000-0000-4000-8000-0000000000aa")
    finally:
        dependencies._remote_suppliers_client.cache_clear()

    assert response.status_code == 501
    assert "SUPPLIERS_JWT_KEY" in response.json()["detail"]
