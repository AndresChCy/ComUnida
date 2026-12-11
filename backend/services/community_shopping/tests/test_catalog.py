"""Fachada de solo lectura del catálogo de Suppliers (para que el frontend obtenga ids reales)."""

from uuid import uuid4

from app.shared.exceptions import ExternalServiceError
from tests.conftest import API


def test_lists_the_catalog_with_supplier_and_lots(client, fake_suppliers):
    rice = fake_suppliers.add_product(
        "Arroz grado 1", offers=((10, "bolsa", "1", "kg", "8000"), (100, "bolsa", "1", "kg", "72000"))
    )

    response = client.get(f"{API}/catalog")

    assert response.status_code == 200
    [product] = response.json()
    assert product["id"] == str(rice.id)
    assert product["supplier"] == {"id": str(rice.supplier.id), "name": "Mayorista Sur"}
    assert (product["name"], product["brand"], product["category"]) == ("Arroz grado 1", "Tucapel", "Granos")
    assert [(o["quantity"], o["total_price"], o["unit_content"], o["content_unit"]) for o in product["offers"]] == [
        (10, "8000.00", "1.000", "kg"), (100, "72000.00", "1.000", "kg")]


def test_filters_and_pagination_are_forwarded(client, fake_suppliers):
    sur = fake_suppliers.add_product("Arroz grado 1", supplier_name="Sur")
    fake_suppliers.add_product("Aceite", supplier_name="Norte", category="Aceites")

    def names(**params):
        return [p["name"] for p in client.get(f"{API}/catalog", params=params).json()]

    assert names(supplier_id=str(sur.supplier.id)) == ["Arroz grado 1"]
    assert names(category="aceites") == ["Aceite"]
    assert names(name="ARROZ") == ["Arroz grado 1"]
    assert names(limit=1) == ["Aceite"]
    assert names(limit=1, offset=1) == ["Arroz grado 1"]


def test_invalid_query_parameters_are_422(client):
    assert client.get(f"{API}/catalog", params={"limit": 0}).status_code == 422
    assert client.get(f"{API}/catalog", params={"limit": 501}).status_code == 422
    assert client.get(f"{API}/catalog", params={"offset": -1}).status_code == 422
    assert client.get(f"{API}/catalog", params={"supplier_id": "x"}).status_code == 422


def test_get_one_product(client, fake_suppliers):
    product = fake_suppliers.add_product("Arroz grado 1")

    response = client.get(f"{API}/catalog/{product.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(product.id)
    assert response.json()["offers"][0]["currency"] == "CLP"


def test_unknown_or_deactivated_product_is_404(client, fake_suppliers):
    product = fake_suppliers.add_product()
    fake_suppliers.deactivate(product.id)

    assert client.get(f"{API}/catalog/{uuid4()}").status_code == 404
    assert client.get(f"{API}/catalog/{product.id}").status_code == 404
    assert client.get(f"{API}/catalog/no-es-uuid").status_code == 422


def test_suppliers_unavailable_is_503(client, fake_suppliers):
    fake_suppliers.error = ExternalServiceError("The suppliers service is not available")

    assert client.get(f"{API}/catalog").status_code == 503
    assert client.get(f"{API}/catalog/{uuid4()}").status_code == 503


def test_the_facade_is_read_only(client):
    assert client.post(f"{API}/catalog", json={}).status_code == 405
    assert client.delete(f"{API}/catalog/{uuid4()}").status_code == 405


def test_unconfigured_integration_is_501_not_a_crash(plain_client, monkeypatch):
    import dataclasses

    from app import dependencies
    from app.shared.config import get_settings

    # Hermético: aunque el .env local defina SUPPLIERS_JWT_KEY, aquí no hay clave.
    monkeypatch.setattr(
        "app.dependencies.get_settings",
        lambda: dataclasses.replace(get_settings(), suppliers_jwt_key=None),
    )
    dependencies._remote_suppliers_client.cache_clear()

    try:
        response = plain_client.get(f"{API}/catalog")
    finally:
        dependencies._remote_suppliers_client.cache_clear()

    assert response.status_code == 501
    assert "SUPPLIERS_JWT_KEY" in response.json()["detail"]
