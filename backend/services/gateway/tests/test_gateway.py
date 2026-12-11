import time

import httpx2
import jwt
import pytest

from tests.conftest import SUPPLIERS_KEY, USER_ID

API = "/api/v1"


# ------------------------------------------------------------------ autenticación
def test_public_auth_routes_need_no_token_and_never_forward_one(client, upstreams):
    response = client.post(f"{API}/auth/login", data={"username": "a@b.cl", "password": "x"},
                           headers={"Authorization": "Bearer ignorado"})

    assert response.status_code == 200
    call = upstreams.to("users")[0]
    assert call.url.path == f"{API}/auth/login"
    assert "authorization" not in call.headers


def test_protected_routes_reject_missing_or_bad_tokens(client, upstreams, make_token, keypair):
    cases = {
        "missing": {},
        "garbage": {"Authorization": "Bearer abc.def.ghi"},
        "not bearer": {"Authorization": "Basic Zm9vOmJhcg=="},
        "wrong audience": {"Authorization": f"Bearer {make_token(audience=('community-service',))}"},
        "wrong issuer": {"Authorization": f"Bearer {make_token(issuer='evil')}"},
        "expired": {"Authorization": f"Bearer {make_token(ttl=-60)}"},
        "hs256 with public key": {"Authorization": "Bearer " + jwt.encode(
            {"sub": str(USER_ID), "iss": "users-service", "aud": ["api-gateway"],
             "iat": int(time.time()), "exp": int(time.time()) + 60}, "x" * 40, algorithm="HS256")},
    }

    for name, headers in cases.items():
        response = client.get(f"{API}/communities", headers=headers)
        assert response.status_code == 401, name
        assert response.headers["www-authenticate"] == "Bearer", name

    assert upstreams.calls == []            # nada llegó a los microservicios


def test_valid_token_is_forwarded_unchanged_to_community(client, upstreams, auth):
    response = client.get(f"{API}/communities?limit=5&q=a&q=b", headers=auth)

    assert response.status_code == 200 and response.json() == {"ok": "community"}
    call = upstreams.to("community")[0]
    assert call.headers["authorization"] == auth["Authorization"]
    assert call.url.path == f"{API}/communities/"
    assert call.url.params.multi_items() == [("limit", "5"), ("q", "a"), ("q", "b")]


def test_catalog_goes_through_community_facade(client, upstreams, auth):
    client.get(f"{API}/catalog", headers=auth)

    assert len(upstreams.to("community")) == 1 and upstreams.to("suppliers") == []


def test_user_communities_route_goes_to_community_and_profile_to_users(client, upstreams, auth):
    client.get(f"{API}/users/{USER_ID}/communities", headers=auth)
    client.get(f"{API}/users/me", headers=auth)

    assert [c.url.path for c in upstreams.to("community")] == [f"{API}/users/{USER_ID}/communities"]
    assert [c.url.path for c in upstreams.to("users")] == [f"{API}/users/me"]


# ------------------------------------------------------------------ cabeceras y cuerpo
def test_client_cannot_spoof_forwarding_headers_and_request_id_is_propagated(client, upstreams, auth):
    response = client.get(f"{API}/orders", headers={**auth, "X-Forwarded-For": "6.6.6.6",
                                                    "X-Request-ID": "abc-12345678"})

    call = upstreams.to("community")[0]
    assert call.headers["x-forwarded-for"] != "6.6.6.6"
    assert call.headers["x-request-id"] == "abc-12345678"
    assert response.headers["x-request-id"] == "abc-12345678"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_invalid_request_id_is_replaced(client, upstreams, auth):
    response = client.get(f"{API}/orders", headers={**auth, "X-Request-ID": "x\ty"})

    assert len(response.headers["x-request-id"]) == 32


def test_body_and_status_of_upstream_are_preserved(client, upstreams, auth):
    upstreams.handlers["community"] = lambda r: httpx2.Response(
        409, json={"detail": "Order is closed"}, headers={"Retry-After": "3"})

    response = client.post(f"{API}/orders/1/participants", json={"quantity": "2"}, headers=auth)

    assert response.status_code == 409 and response.json() == {"detail": "Order is closed"}
    assert response.headers["retry-after"] == "3"
    assert upstreams.to("community")[0].read() == b'{"quantity":"2"}'


def test_oversized_body_is_rejected_before_reaching_the_service(client, upstreams, auth):
    response = client.post(f"{API}/orders", content=b"x" * 1001, headers=auth)

    assert response.status_code == 413 and upstreams.calls == []


# ------------------------------------------------------------------ rutas no expuestas
def test_internal_and_unknown_routes_are_404_even_with_a_valid_token(client, upstreams, auth):
    for path in ("/auth/service-token", "/internal/users/x", "/nope", "/admin"):
        assert client.request("POST", f"{API}{path}", headers=auth).status_code == 404, path

    assert upstreams.calls == []


def test_encoded_separators_are_rejected(client, upstreams, auth):
    for path in ("/communities/%2e%2e/internal/users/x", "/communities%2Finternal", "/orders/a%5cb"):
        assert client.get(f"{API}{path}", headers=auth).status_code == 404, path

    assert upstreams.calls == []


# ------------------------------------------------------------------ fallos de los servicios
def test_unreachable_service_is_502_and_timeout_is_504(client, upstreams, auth):
    upstreams.fail["community"] = httpx2.ConnectError("boom")
    assert client.get(f"{API}/communities", headers=auth).json() == {"detail": "UPSTREAM_UNAVAILABLE"}

    upstreams.fail["community"] = httpx2.ReadTimeout("slow")
    response = client.get(f"{API}/communities", headers=auth)
    assert response.status_code == 504 and response.json() == {"detail": "UPSTREAM_TIMEOUT"}


# ------------------------------------------------------------------ administración de Suppliers
def _users_me(is_superuser=True, is_active=True, user_id=USER_ID):
    return lambda r: httpx2.Response(
        200, json={"id": str(user_id), "is_superuser": is_superuser, "is_active": is_active})


def test_admin_route_requires_superuser(client, upstreams, auth):
    upstreams.handlers["users"] = _users_me(is_superuser=False)

    response = client.get(f"{API}/admin/suppliers", headers=auth)

    assert response.status_code == 403 and response.json() == {"detail": "ADMIN_REQUIRED"}
    assert upstreams.to("suppliers") == []


def test_admin_gets_a_short_lived_scoped_token_for_suppliers(client, upstreams, auth):
    upstreams.handlers["users"] = _users_me()

    response = client.patch(f"{API}/admin/products/5", json={"name": "x"}, headers=auth)

    assert response.status_code == 200
    call = upstreams.to("suppliers")[0]
    assert call.url.path == f"{API}/products/5"
    assert call.headers["authorization"] != auth["Authorization"]      # el token de usuario NO sale
    claims = jwt.decode(call.headers["authorization"].split()[1], SUPPLIERS_KEY, algorithms=["HS256"],
                        audience="suppliers")
    assert claims["sub"] == str(USER_ID)
    assert set(claims["scope"].split()) >= {"catalog:read", "catalog:write", "purchases:send"}
    assert claims["exp"] - claims["iat"] <= 60
    # A Users se le pregunta con el token del propio usuario.
    assert upstreams.to("users")[0].headers["authorization"] == auth["Authorization"]


def test_admin_check_is_cached_but_denials_are_not(client, upstreams, auth):
    upstreams.handlers["users"] = _users_me()
    client.get(f"{API}/admin/suppliers", headers=auth)
    client.get(f"{API}/admin/suppliers", headers=auth)
    assert len(upstreams.to("users")) == 1


def test_inactive_or_mismatched_profile_is_not_admin(client, upstreams, auth):
    upstreams.handlers["users"] = _users_me(is_active=False)
    assert client.get(f"{API}/admin/suppliers", headers=auth).status_code == 403

    upstreams.handlers["users"] = _users_me(user_id="99999999-9999-4999-8999-999999999999")
    assert client.get(f"{API}/admin/suppliers", headers=auth).status_code == 403


def test_users_down_is_503_not_403(client, upstreams, auth):
    upstreams.fail["users"] = httpx2.ConnectError("down")

    response = client.get(f"{API}/admin/suppliers", headers=auth)

    assert response.status_code == 503 and response.json() == {"detail": "USERS_UNAVAILABLE"}


def test_admin_without_suppliers_key_is_501(make_client, settings, upstreams, auth):
    from dataclasses import replace
    client = make_client(replace(settings, suppliers_jwt_key=None))

    assert client.get(f"{API}/admin/suppliers", headers=auth).status_code == 501
    assert upstreams.calls == []


def test_admin_route_without_token_is_401(client):
    assert client.get(f"{API}/admin/suppliers").status_code == 401


# ------------------------------------------------------------------ composición y salud
def test_overview_combines_users_and_community(client, upstreams, auth):
    upstreams.handlers["users"] = lambda r: httpx2.Response(200, json={"id": str(USER_ID), "first_name": "Ana"})
    upstreams.handlers["community"] = lambda r: httpx2.Response(200, json=[{"id": "c1"}])

    response = client.get(f"{API}/me/overview", headers=auth)

    assert response.json() == {"user": {"id": str(USER_ID), "first_name": "Ana"},
                               "communities": [{"id": "c1"}], "degraded": []}
    assert upstreams.to("community")[0].url.path == f"{API}/users/{USER_ID}/communities"


def test_overview_degrades_when_community_fails(client, upstreams, auth):
    upstreams.handlers["users"] = lambda r: httpx2.Response(200, json={"id": str(USER_ID)})
    upstreams.fail["community"] = httpx2.ConnectError("down")

    body = client.get(f"{API}/me/overview", headers=auth).json()

    assert body["communities"] is None and body["degraded"] == ["community"]


def test_overview_needs_users_and_a_token(client, upstreams, auth):
    assert client.get(f"{API}/me/overview").status_code == 401

    upstreams.fail["users"] = httpx2.ConnectError("down")
    assert client.get(f"{API}/me/overview", headers=auth).status_code == 503


def test_health_and_readiness(client, upstreams):
    for host in ("users", "community", "suppliers", "payments"):
        upstreams.handlers[host] = lambda r: httpx2.Response(200, json={"status": "ok"})

    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/ready").json()["status"] == "ok"
    assert set(client.get("/health/ready").json()["services"]) == {"users", "community", "suppliers", "payments"}

    upstreams.fail["suppliers"] = httpx2.ConnectError("down")
    response = client.get("/health/ready")
    assert response.status_code == 503 and response.json()["services"]["suppliers"] == "unreachable"


# ----------------------------------------------------------------------------- pagos

def test_starting_a_payment_needs_a_token_and_forwards_it(client, upstreams, auth):
    assert client.post(f"{API}/payments", json={"order_id": "x"}).status_code == 401
    assert upstreams.to("payments") == []

    response = client.post(f"{API}/payments", json={"order_id": "x"}, headers=auth)

    assert response.status_code == 200 and response.json() == {"ok": "payments"}
    call = upstreams.to("payments")[0]
    assert call.url.path == "/api/v1/payments"
    assert call.headers["authorization"] == auth["Authorization"]     # el servicio revalida su audiencia


def test_return_from_transbank_is_public_and_keeps_the_redirect(client, upstreams):
    upstreams.handlers["payments"] = lambda r: httpx2.Response(
        303, headers={"location": "http://localhost:5173/?pago=aprobado&pedido=1"}
    )

    response = client.post(
        f"{API}/payments/return", data={"token_ws": "tok-1"}, follow_redirects=False
    )

    assert response.status_code == 303
    assert response.headers["location"] == "http://localhost:5173/?pago=aprobado&pedido=1"
    call = upstreams.to("payments")[0]
    assert call.url.path == "/api/v1/payments/return"
    assert b"token_ws=tok-1" in call.content
    assert "authorization" not in call.headers

    client.get(f"{API}/payments/return?TBK_TOKEN=abc", follow_redirects=False)     # anulado: GET
    assert upstreams.to("payments")[1].url.query == b"TBK_TOKEN=abc"


def test_other_payment_paths_and_the_internal_api_are_not_exposed(client, upstreams, auth):
    for path in ("/payments/abc", "/payments/return/x", "/internal/v1/orders/x/payments/prepare"):
        assert client.post(f"{API}{path}", headers=auth).status_code == 404

    assert client.post("/internal/v1/orders/x/payments/prepare", headers=auth).status_code == 404
    assert upstreams.to("payments") == [] and upstreams.to("community") == []


def test_payments_upstream_failures_are_mapped(client, upstreams, auth):
    upstreams.fail["payments"] = httpx2.ConnectError("down")
    assert client.post(f"{API}/payments", json={}, headers=auth).status_code == 502

    upstreams.fail["payments"] = httpx2.ReadTimeout("slow")
    assert client.post(f"{API}/payments", json={}, headers=auth).status_code == 504


def test_startup_fails_without_payments_url(make_client, settings):
    from dataclasses import replace

    with pytest.raises(RuntimeError, match="PAYMENTS_URL"):
        make_client(replace(settings, payments_url=None))
