"""API REST (FastAPI): autenticación, autorización y operaciones de negocio."""

import re

import pytest

from app.shared.exceptions import ExternalServiceError
from app.shared.security import ALL_PERMISSIONS, Permission
from tests.conftest import API, bearer, make_token

P = Permission

# Permiso exigido por cada endpoint. Si se añade una ruta sin permiso, la prueba
# `test_the_permission_table_covers_every_route` falla.
REQUIRED = {
    ("POST", "/suppliers"): P.CATALOG_WRITE,
    ("GET", "/suppliers"): P.CATALOG_READ,
    ("GET", "/suppliers/{supplier_id}"): P.CATALOG_READ,
    ("PATCH", "/suppliers/{supplier_id}"): P.CATALOG_WRITE,
    ("DELETE", "/suppliers/{supplier_id}"): P.CATALOG_WRITE,
    ("GET", "/catalog"): P.CATALOG_READ,
    ("GET", "/catalog/{product_id}"): P.CATALOG_READ,
    ("POST", "/suppliers/{supplier_id}/products"): P.CATALOG_WRITE,
    ("PATCH", "/products/{product_id}"): P.CATALOG_WRITE,
    ("DELETE", "/products/{product_id}"): P.CATALOG_WRITE,
    ("POST", "/products/{product_id}/offers"): P.CATALOG_WRITE,
    ("PATCH", "/offers/{offer_id}"): P.CATALOG_WRITE,
    ("DELETE", "/offers/{offer_id}"): P.CATALOG_WRITE,
    ("POST", "/purchase-requests"): P.PURCHASES_WRITE,
    ("GET", "/purchase-requests"): P.PURCHASES_READ,
    ("GET", "/purchase-requests/{request_id}"): P.PURCHASES_READ,
    ("PATCH", "/purchase-requests/{request_id}/status"): P.PURCHASES_WRITE,
    ("POST", "/purchase-requests/{request_id}/send"): P.PURCHASES_SEND,
}
ZERO = "00000000-0000-0000-0000-000000000001"


def _url(template: str) -> str:
    return API + re.sub(r"\{[^}]+\}", ZERO, template)


def _send(client, method, template, headers=None):
    return client.request(method, _url(template), headers=headers, json={} if method in {"POST", "PATCH"} else None)


# ============================================================ autenticación

def test_health_is_public(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_the_permission_table_covers_every_route(client):
    schema = client.get("/openapi.json").json()
    routes = {
        (method.upper(), path.removeprefix(API))
        for path, item in schema["paths"].items()
        if path != "/health"
        for method in item
        if method in {"get", "post", "patch", "put", "delete"}
    }

    assert routes == set(REQUIRED)
    assert len(routes) == 18


@pytest.mark.parametrize("method,template", sorted(REQUIRED))
def test_every_endpoint_rejects_missing_and_invalid_tokens(client, method, template):
    for headers in [
        None,
        {"Authorization": "Bearer basura"},
        {"Authorization": "Basic abc"},
        {"Authorization": f"Bearer {make_token(*ALL_PERMISSIONS, expires_in=-3600)}"},        # expirado
        {"Authorization": f"Bearer {make_token(*ALL_PERMISSIONS, aud='otro-servicio')}"},    # otra audiencia
        {"Authorization": f"Bearer {make_token(*ALL_PERMISSIONS, key='x' * 40)}"},            # firma falsa
    ]:
        response = _send(client, method, template, headers)

        assert response.status_code == 401, f"{method} {template} con {headers}"
        assert response.headers["WWW-Authenticate"] == "Bearer"
        assert isinstance(response.json()["detail"], str)


@pytest.mark.parametrize("method,template", sorted(REQUIRED))
def test_every_endpoint_enforces_its_own_permission(client, method, template):
    required = REQUIRED[(method, template)]
    without = bearer(*(p for p in P if p != required))
    only = bearer(required)

    denied = _send(client, method, template, without)
    allowed = _send(client, method, template, only)

    assert denied.status_code == 403, f"{method} {template}"
    assert denied.json() == {"detail": f"Missing permission: {required.value}"}
    assert allowed.status_code not in (401, 403)       # pasa la autorización (luego 404/422...)


def test_a_valid_token_without_any_permission_is_forbidden(client):
    assert client.get(API + "/suppliers", headers=bearer()).status_code == 403


def test_authentication_runs_before_body_validation(client):
    """Un cuerpo inválido sin token es 401, no 422: no se filtra el esquema a anónimos."""
    response = client.post(API + "/suppliers", json={"basura": 1})

    assert response.status_code == 401


def test_admin_role_has_every_permission(client):
    headers = {"Authorization": f"Bearer {make_token(scope=None, roles=['admin'])}"}

    assert client.get(API + "/suppliers", headers=headers).status_code == 200


def test_there_is_no_cors_for_browsers(client):
    """La API es privada: no habilita CORS (el frontend entra por un gateway)."""
    response = client.options(API + "/suppliers", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})

    assert "access-control-allow-origin" not in {k.lower() for k in response.headers}


# ============================================================== proveedores

def _supplier(client, admin, **overrides):
    data = {"name": "Mayorista Sur", "email": "ventas@mayoristasur.cl", "rut": "76.123.456-7"}
    data.update(overrides)
    response = client.post(API + "/suppliers", json=data, headers=admin)
    assert response.status_code == 201, response.text

    return response.json()


def test_supplier_crud(client, admin):
    created = _supplier(client, admin, phone="123", address="Av. 1")

    assert created["is_active"] is True and created["id"]
    assert client.get(f"{API}/suppliers/{created['id']}", headers=admin).json()["name"] == "Mayorista Sur"

    patched = client.patch(f"{API}/suppliers/{created['id']}", headers=admin,
                           json={"name": "Sur SpA", "phone": None}).json()
    assert patched["name"] == "Sur SpA" and patched["phone"] is None and patched["address"] == "Av. 1"

    deleted = client.delete(f"{API}/suppliers/{created['id']}", headers=admin)
    assert deleted.status_code == 200 and deleted.json()["is_active"] is False
    assert client.get(f"{API}/suppliers/{created['id']}", headers=admin).json()["name"] == "Sur SpA"   # no se borró


def test_list_suppliers(client, admin):
    keep = _supplier(client, admin, name="Alfa")
    drop = _supplier(client, admin, name="Bravo")
    client.delete(f"{API}/suppliers/{drop['id']}", headers=admin)

    assert [s["id"] for s in client.get(API + "/suppliers", headers=admin).json()] == [keep["id"]]
    both = client.get(API + "/suppliers", params={"include_inactive": True}, headers=admin).json()
    assert [s["name"] for s in both] == ["Alfa", "Bravo"]


@pytest.mark.parametrize("body", [
    {"name": "", "email": "a@b.cl"},
    {"name": "X", "email": "malo"},
    {"name": "X"},                                    # falta el correo
    {"name": "X", "email": "a@b.cl", "id": "x"},      # campo desconocido
    {"name": "X" * 151, "email": "a@b.cl"},
])
def test_invalid_supplier_is_422(client, admin, body):
    assert client.post(API + "/suppliers", json=body, headers=admin).status_code == 422


def test_supplier_errors(client, admin):
    assert client.get(f"{API}/suppliers/{ZERO}", headers=admin).status_code == 404
    assert client.get(f"{API}/suppliers/no-es-uuid", headers=admin).status_code == 422
    created = _supplier(client, admin)
    assert client.patch(f"{API}/suppliers/{created['id']}", json={}, headers=admin).status_code == 422
    assert client.patch(f"{API}/suppliers/{created['id']}", json={"nope": 1}, headers=admin).status_code == 422


def test_business_errors_use_the_detail_format(client, admin):
    response = client.get(f"{API}/suppliers/{ZERO}", headers=admin)

    assert response.json() == {"detail": "Supplier not found"}


# ================================================================== catálogo

def _product(client, admin, supplier_id, **overrides):
    data = {"name": "Arroz grado 1", "brand": "Tucapel", "category": "Granos"}
    data.update(overrides)
    response = client.post(f"{API}/suppliers/{supplier_id}/products", json=data, headers=admin)
    assert response.status_code == 201, response.text

    return response.json()


def _offer(client, admin, product_id, **overrides):
    data = {"quantity": 10, "unit_of_measure": "bolsa", "unit_content": "1", "content_unit": "kg", "total_price": "8000"}
    data.update(overrides)
    response = client.post(f"{API}/products/{product_id}/offers", json=data, headers=admin)
    assert response.status_code == 201, response.text

    return response.json()


def test_product_with_several_independent_offers(client, admin):
    supplier = _supplier(client, admin)
    product = _product(client, admin, supplier["id"])
    small = _offer(client, admin, product["id"], quantity=10, total_price="8000")
    large = _offer(client, admin, product["id"], quantity=100, total_price="72000")

    assert small["id"] != large["id"]
    fetched = client.get(f"{API}/catalog/{product['id']}", headers=admin).json()
    assert fetched["supplier"] == {"id": supplier["id"], "name": "Mayorista Sur", "is_active": True}
    assert [(o["quantity"], o["total_price"], o["unit_content"], o["content_unit"]) for o in fetched["offers"]] == [
        (10, "8000.00", "1.000", "kg"), (100, "72000.00", "1.000", "kg")]


def test_money_is_serialized_as_decimal_text_never_a_json_number(client, admin):
    product = _product(client, admin, _supplier(client, admin)["id"])

    offer = _offer(client, admin, product["id"], total_price=8000.5)         # número JSON de entrada

    assert offer["total_price"] == "8000.50" and isinstance(offer["total_price"], str)
    assert offer["unit_content"] == "1.000"


@pytest.mark.parametrize("overrides", [
    {"quantity": 0}, {"quantity": -1}, {"total_price": "-1"}, {"total_price": "1.999"},
    {"total_price": "abc"}, {"unit_content": "0", "content_unit": "kg"},
    {"unit_content": "1", "content_unit": None},            # contenido sin unidad (regla de negocio)
    {"currency": "PESOS"}, {"unit_of_measure": ""}, {"extra": 1},
])
def test_invalid_offers_are_422(client, admin, overrides):
    product = _product(client, admin, _supplier(client, admin)["id"])
    body = {"quantity": 10, "unit_of_measure": "bolsa", "total_price": "8000"}
    body.update(overrides)
    body = {k: v for k, v in body.items() if v is not None}

    assert client.post(f"{API}/products/{product['id']}/offers", json=body, headers=admin).status_code == 422


def test_offers_for_unknown_products_and_products_for_unknown_suppliers_are_404(client, admin):
    body = {"quantity": 1, "unit_of_measure": "u", "total_price": "1"}

    assert client.post(f"{API}/products/{ZERO}/offers", json=body, headers=admin).status_code == 404
    assert client.post(f"{API}/suppliers/{ZERO}/products", json={"name": "X"}, headers=admin).status_code == 404


def test_unified_catalog_identifies_each_supplier_and_supports_filters(client, admin):
    sur = _supplier(client, admin, name="Sur")
    norte = _supplier(client, admin, name="Norte")
    for supplier in (sur, norte):                         # mismo producto en dos proveedores: no se agrupan
        _offer(client, admin, _product(client, admin, supplier["id"])["id"])
    oil = _product(client, admin, sur["id"], name="Aceite", category="Aceites")
    _offer(client, admin, oil["id"], unit_of_measure="botella")

    everything = client.get(API + "/catalog", headers=admin).json()
    assert len(everything) == 3
    assert {p["supplier"]["name"] for p in everything} == {"Sur", "Norte"}

    def names(**params):
        return sorted(p["name"] for p in client.get(API + "/catalog", params=params, headers=admin).json())

    assert names(supplier_id=norte["id"]) == ["Arroz grado 1"]
    assert names(category="aceites") == ["Aceite"]
    assert names(name="ARROZ") == ["Arroz grado 1", "Arroz grado 1"]
    assert names(name="arroz", supplier_id=sur["id"]) == ["Arroz grado 1"]
    assert names(limit=1) == ["Aceite"]
    assert client.get(API + "/catalog", params={"limit": 501}, headers=admin).status_code == 422


def test_deactivating_hides_from_the_default_catalog_but_keeps_the_record(client, admin):
    supplier = _supplier(client, admin)
    product = _product(client, admin, supplier["id"])
    offer = _offer(client, admin, product["id"])

    assert client.delete(f"{API}/offers/{offer['id']}", headers=admin).json()["is_active"] is False
    assert client.get(API + "/catalog", headers=admin).json() == []                    # sin ofertas activas
    full = client.get(API + "/catalog", params={"include_inactive": True}, headers=admin).json()
    assert [o["id"] for o in full[0]["offers"]] == [offer["id"]]

    client.patch(f"{API}/offers/{offer['id']}", json={"is_active": True}, headers=admin)
    assert len(client.get(API + "/catalog", headers=admin).json()) == 1

    assert client.delete(f"{API}/products/{product['id']}", headers=admin).json()["is_active"] is False
    assert client.get(f"{API}/catalog/{product['id']}", headers=admin).status_code == 404
    assert client.get(f"{API}/catalog/{product['id']}", params={"include_inactive": True}, headers=admin).status_code == 200


def test_product_and_offer_edits(client, admin):
    product = _product(client, admin, _supplier(client, admin)["id"])
    offer = _offer(client, admin, product["id"])

    edited = client.patch(f"{API}/products/{product['id']}", json={"brand": "Miraflores"}, headers=admin).json()
    assert edited["brand"] == "Miraflores" and edited["name"] == "Arroz grado 1"
    assert client.patch(f"{API}/products/{product['id']}", json={"supplier_id": ZERO}, headers=admin).status_code == 422

    updated = client.patch(f"{API}/offers/{offer['id']}", json={"total_price": "8500", "quantity": 12}, headers=admin).json()
    assert (updated["total_price"], updated["quantity"]) == ("8500.00", 12)
    assert client.patch(f"{API}/offers/{ZERO}", json={"quantity": 1}, headers=admin).status_code == 404


# =========================================================== solicitudes

@pytest.fixture()
def shop(client, admin):
    """Un proveedor con arroz en dos lotes (10 x $8.000 y 100 x $72.000)."""
    from types import SimpleNamespace

    supplier = _supplier(client, admin)
    product = _product(client, admin, supplier["id"])

    return SimpleNamespace(
        supplier=supplier, product=product,
        small=_offer(client, admin, product["id"], quantity=10, total_price="8000"),
        large=_offer(client, admin, product["id"], quantity=100, total_price="72000"),
    )


def _request_body(shop, *lots, **overrides):
    items = [{"lot_offer_id": getattr(shop, name)["id"], "number_of_lots": n} for name, n in lots]
    body = {"supplier_id": shop.supplier["id"], "delivery_address": "Av. Los Carrera 1234, Concepción",
            "contact_email": "compras@comunidad.cl", "items": items}
    body.update(overrides)

    return body


def _purchase(client, admin, shop, *lots, **overrides):
    response = client.post(API + "/purchase-requests", json=_request_body(shop, *lots or (("small", 1),), **overrides), headers=admin)
    assert response.status_code == 201, response.text

    return response.json()


def test_create_request_calculates_the_total_in_the_backend(client, admin, shop):
    request = _purchase(client, admin, shop, ("small", 3), ("large", 2))

    assert request["status"] == "DRAFT"
    assert request["total_price"] == "168000.00"          # 3 x 8.000 + 2 x 72.000
    assert request["currency"] == "CLP"
    assert request["supplier_id"] == shop.supplier["id"]
    by_offer = {i["lot_offer_id"]: i for i in request["items"]}
    assert by_offer[shop.small["id"]]["subtotal"] == "24000.00"
    assert by_offer[shop.small["id"]]["unit_price"] == "8000.00"
    assert by_offer[shop.large["id"]]["number_of_lots"] == 2
    assert request["sent_at"] is None


@pytest.mark.parametrize("extra", [
    {"total_price": "1"},                                   # el total no se acepta
    {"items": [{"lot_offer_id": ZERO, "number_of_lots": 1, "unit_price": "1"}]},   # ni el precio por lote
    {"items": [{"lot_offer_id": ZERO, "number_of_lots": 1, "subtotal": "1"}]},
])
def test_client_supplied_prices_are_rejected(client, admin, shop, extra):
    body = _request_body(shop, ("small", 1))
    body.update(extra)

    assert client.post(API + "/purchase-requests", json=body, headers=admin).status_code == 422


def test_request_keeps_historic_prices(client, admin, shop):
    request = _purchase(client, admin, shop, ("small", 2))

    client.patch(f"{API}/offers/{shop.small['id']}", json={"total_price": "9999", "quantity": 20}, headers=admin)
    client.delete(f"{API}/offers/{shop.small['id']}", headers=admin)

    item = client.get(f"{API}/purchase-requests/{request['id']}", headers=admin).json()["items"][0]
    assert (item["unit_price"], item["subtotal"], item["lot_quantity"]) == ("8000.00", "16000.00", 10)


def test_request_validation_errors(client, admin, shop):
    other = _supplier(client, admin, name="Norte")
    foreign = _offer(client, admin, _product(client, admin, other["id"])["id"])
    client.delete(f"{API}/offers/{shop.large['id']}", headers=admin)

    def post(body):
        return client.post(API + "/purchase-requests", json=body, headers=admin).status_code

    ok = _request_body(shop, ("small", 1))
    assert post({**ok, "supplier_id": ZERO}) == 404                                    # proveedor inexistente
    assert post({**ok, "items": [{"lot_offer_id": ZERO, "number_of_lots": 1}]}) == 404  # oferta inexistente
    assert post({**ok, "items": [{"lot_offer_id": foreign["id"], "number_of_lots": 1}]}) == 422   # de otro proveedor
    assert post(_request_body(shop, ("large", 1))) == 409                              # oferta inactiva
    assert post(_request_body(shop, ("small", 0))) == 422
    assert post(_request_body(shop, ("small", -3))) == 422
    assert post({**ok, "items": []}) == 422
    assert post({**ok, "contact_email": "malo"}) == 422
    assert post({**ok, "delivery_address": ""}) == 422
    client.delete(f"{API}/suppliers/{shop.supplier['id']}", headers=admin)
    assert post(ok) == 409                                                              # proveedor inactivo


def test_get_and_list_requests(client, admin, shop):
    first = _purchase(client, admin, shop)
    second = _purchase(client, admin, shop, ("large", 1), source_order_id="11111111-2222-3333-4444-555555555555")

    assert client.get(f"{API}/purchase-requests/{first['id']}", headers=admin).json()["id"] == first["id"]
    assert client.get(f"{API}/purchase-requests/{ZERO}", headers=admin).status_code == 404
    assert len(client.get(API + "/purchase-requests", headers=admin).json()) == 2
    by_order = client.get(API + "/purchase-requests", params={"source_order_id": "11111111-2222-3333-4444-555555555555"}, headers=admin).json()
    assert [r["id"] for r in by_order] == [second["id"]]
    assert client.get(API + "/purchase-requests", params={"status": "NOPE"}, headers=admin).status_code == 422


def test_status_transitions(client, admin, shop):
    request = _purchase(client, admin, shop)
    url = f"{API}/purchase-requests/{request['id']}/status"

    def patch(status):
        return client.patch(url, json={"status": status}, headers=admin)

    assert patch("CONFIRMED").status_code == 409            # DRAFT -> CONFIRMED
    assert patch("SENT").status_code == 409                 # solo lo fija el envío
    assert patch("FAILED").status_code == 409
    assert patch("ARCHIVED").status_code == 422             # valor inexistente
    assert patch("PENDING_SEND").json()["status"] == "PENDING_SEND"
    client.post(f"{API}/purchase-requests/{request['id']}/send", headers=admin)
    assert patch("CONFIRMED").json()["status"] == "CONFIRMED"
    assert patch("CANCELLED").status_code == 409            # CONFIRMED es final
    assert client.patch(f"{API}/purchase-requests/{ZERO}/status", json={"status": "CANCELLED"}, headers=admin).status_code == 404


def test_sending_emails_the_supplier_once(client, admin, shop, notifier):
    request = _purchase(client, admin, shop, ("small", 3), ("large", 2))
    assert notifier.sent == []                               # crear no envía

    sent = client.post(f"{API}/purchase-requests/{request['id']}/send", headers=admin)
    again = client.post(f"{API}/purchase-requests/{request['id']}/send", headers=admin)

    assert sent.status_code == again.status_code == 200
    assert sent.json()["status"] == again.json()["status"] == "SENT"          # SENT, no CONFIRMED
    assert sent.json()["sent_at"] is not None
    assert len(notifier.sent) == 1                                            # idempotente
    assert notifier.sent[0].supplier_email == "ventas@mayoristasur.cl"


def test_a_failed_send_is_502_marks_failed_and_can_be_retried(client, admin, shop, notifier):
    request = _purchase(client, admin, shop)
    notifier.error = ExternalServiceError("Could not send the purchase request email")

    response = client.post(f"{API}/purchase-requests/{request['id']}/send", headers=admin)

    assert response.status_code == 502
    assert response.json() == {"detail": "Could not send the purchase request email"}
    failed = client.get(f"{API}/purchase-requests/{request['id']}", headers=admin).json()
    assert failed["status"] == "FAILED"
    assert failed["last_error"] == "Email delivery failed: ExternalServiceError"

    notifier.error = None
    retried = client.post(f"{API}/purchase-requests/{request['id']}/send", headers=admin)
    assert retried.status_code == 200 and retried.json()["status"] == "SENT" and retried.json()["last_error"] is None
    assert len(notifier.sent) == 1


def test_send_conflicts_and_not_found(client, admin, shop):
    request = _purchase(client, admin, shop)
    client.patch(f"{API}/purchase-requests/{request['id']}/status", json={"status": "CANCELLED"}, headers=admin)

    assert client.post(f"{API}/purchase-requests/{request['id']}/send", headers=admin).status_code == 409
    assert client.post(f"{API}/purchase-requests/{ZERO}/send", headers=admin).status_code == 404
