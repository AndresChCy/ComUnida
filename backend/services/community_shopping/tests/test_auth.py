"""Autenticación: la identidad sale del JWT de Users, nunca del cuerpo de la petición."""

import time
import uuid
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.dependencies import get_communities_public, get_db, get_users_client
from app.main import app
from app.modules.communities.public import CommunityRole
from app.shared.auth import get_token_validator
from app.shared.config import Settings
from app.shared.security import JWTValidator
from tests.conftest import API, _override_db, future_closing


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()
    return private, public


PRIVATE, PUBLIC = _keypair()
OTHER_PRIVATE, _ = _keypair()
ISS, AUD = "users-service", "community-service"


def make_token(user_id, *, key=PRIVATE, alg="RS256", **overrides):
    now = int(time.time())
    claims = {
        "iss": ISS, "sub": str(user_id), "aud": ["users-service", AUD, "orders-service"],
        "iat": now, "exp": now + 1800, "jti": uuid4().hex,
    }
    claims.update(overrides)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key, algorithm=alg)


def bearer(user_id, **kw):
    return {"Authorization": f"Bearer {make_token(user_id, **kw)}"}


@pytest.fixture()
def api(session_factory, fake_users):
    """Composición REAL de communities + orders, con JWT real y Users simulado."""
    app.dependency_overrides[get_db] = _override_db(session_factory)
    app.dependency_overrides[get_token_validator] = lambda: JWTValidator(PUBLIC, issuer=ISS, audience=AUD)
    app.dependency_overrides[get_users_client] = lambda: fake_users
    yield TestClient(app)
    app.dependency_overrides.clear()


def new_community(api, owner, **extra):
    response = api.post(
        f"{API}/communities/",
        json={"name": "Vecinos", "location": "Concepción", **extra},
        headers=bearer(owner),
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def new_order(api, owner, community_id):
    response = api.post(
        f"{API}/orders",
        json={"community_id": community_id, "title": "Arroz", "goal_amount": "10", "unit": "KG", "closing_at": future_closing()},
        headers=bearer(owner),
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


# ------------------------------------------------------------------ todo /api/v1 exige token
def _endpoints():
    some, other = str(uuid4()), str(uuid4())
    return [
        ("GET", "/communities/", None), ("POST", "/communities/", {"name": "x", "location": "y"}),
        ("GET", f"/communities/{some}", None), ("GET", f"/communities/{some}/members", None),
        ("POST", f"/communities/{some}/members", {"user_id": other}),
        ("GET", f"/users/{other}/communities", None),
        ("POST", "/orders", {"community_id": some, "title": "t", "goal_amount": "1", "unit": "KG", "closing_at": future_closing()}),
        ("GET", f"/orders/{some}", None), ("PATCH", f"/orders/{some}/status", {"status": "CLOSED"}),
        ("GET", f"/communities/{some}/orders", None),
        ("POST", f"/orders/{some}/participants", {"quantity": "1"}),
        ("GET", f"/orders/{some}/participants", None),
        ("DELETE", f"/orders/{some}/participants/{other}", None),
    ]


@pytest.mark.parametrize(("method", "path", "body"), _endpoints())
def test_every_endpoint_requires_a_token(api, method, path, body):
    response = api.request(method, f"{API}{path}", json=body)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_health_and_root_stay_public(api):
    assert api.get("/health").status_code == 200
    assert api.get("/").status_code == 200


def test_invalid_tokens_are_rejected(api):
    user, now = uuid4(), int(time.time())
    import base64, json

    def b64(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    none_token = f"{b64(json.dumps({'alg': 'none'}).encode())}.{b64(json.dumps({'sub': str(user), 'iss': ISS, 'aud': AUD, 'iat': now, 'exp': now + 99}).encode())}."
    bad = [
        make_token(user, key=OTHER_PRIVATE),                       # firma de otra clave
        make_token(user, iat=now - 7200, exp=now - 3600),          # expirado
        make_token(user, aud=["orders-service"]),                  # otra audiencia
        make_token(user, aud=["users-service"]),                   # token de servicio / solo para Users
        make_token(user, iss="evil"),                              # otro emisor
        make_token("12345678-5"),                                  # sub no es UUID
        none_token,                                                # alg=none
        "garbage",
    ]
    for token in bad:
        response = api.get(f"{API}/communities/", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401, token[:30]
    assert api.get(f"{API}/communities/", headers={"Authorization": "Basic abc"}).status_code == 401


def test_a_valid_token_is_accepted(api):
    assert api.get(f"{API}/communities/", headers=bearer(uuid4())).status_code == 200


# ------------------------------------------------------------------ identidad = token
def test_creator_comes_from_the_token_and_becomes_admin(api, make_user):
    owner = make_user()
    community_id = new_community(api, owner)            # sin `created_by` en el cuerpo
    community = api.get(f"{API}/communities/{community_id}", headers=bearer(owner)).json()
    assert community["created_by"] == str(owner)
    members = api.get(f"{API}/communities/{community_id}/members", headers=bearer(owner)).json()
    assert [(m["user_id"], m["role"]) for m in members] == [(str(owner), "ADMIN")]


def test_legacy_body_field_is_accepted_only_if_it_matches_the_token(api, make_user):
    owner, victim = make_user(), make_user()
    assert new_community(api, owner, created_by=str(owner))      # coincide: ok

    spoof = api.post(
        f"{API}/communities/",
        json={"name": "Falsa", "location": "X", "created_by": str(victim)},
        headers=bearer(owner),
    )
    assert spoof.status_code == 403                               # suplantación
    names = [c["name"] for c in api.get(f"{API}/communities/", headers=bearer(owner)).json()]
    assert "Falsa" not in names


def test_a_valid_token_of_an_inactive_user_cannot_create_things(api, make_user):
    """El JWT sigue vigente tras desactivar al usuario: Users manda (404 'User not found')."""
    ghost = make_user(active=False)
    response = api.post(
        f"{API}/communities/", json={"name": "N", "location": "L"}, headers=bearer(ghost)
    )
    assert (response.status_code, response.json()["detail"]) == (404, "User not found")


def test_a_token_for_a_user_unknown_to_users_is_not_enough(api):
    response = api.post(
        f"{API}/communities/", json={"name": "N", "location": "L"}, headers=bearer(uuid4())
    )
    assert response.status_code == 404


# ------------------------------------------------------------------ miembros
def test_only_a_community_admin_token_can_add_members(api, make_user):
    admin, member, outsider = make_user(), make_user(), make_user()
    community_id = new_community(api, admin)
    url = f"{API}/communities/{community_id}/members"

    assert api.post(url, json={"user_id": str(member)}, headers=bearer(outsider)).status_code == 403
    assert api.post(url, json={"user_id": str(member)}, headers=bearer(admin)).status_code == 201
    # El miembro (sin ser ADMIN) no puede invitar a otros aunque lo intente.
    assert api.post(url, json={"user_id": str(outsider)}, headers=bearer(member)).status_code == 403


def test_acting_user_id_in_the_body_cannot_borrow_an_admin_identity(api, make_user):
    admin, attacker, target = make_user(), make_user(), make_user()
    community_id = new_community(api, admin)
    response = api.post(
        f"{API}/communities/{community_id}/members",
        json={"user_id": str(target), "acting_user_id": str(admin)},   # intenta pasar por admin
        headers=bearer(attacker),
    )
    assert response.status_code == 403
    members = api.get(f"{API}/communities/{community_id}/members", headers=bearer(admin)).json()
    assert len(members) == 1


def test_a_deactivated_admin_cannot_add_members_even_with_a_valid_token(api, fake_users, make_user):
    admin, member = make_user(), make_user()
    community_id = new_community(api, admin)
    fake_users.users[admin] = False                       # Users lo desactiva; su JWT sigue vigente
    response = api.post(
        f"{API}/communities/{community_id}/members", json={"user_id": str(member)}, headers=bearer(admin)
    )
    assert response.status_code == 404


def test_users_can_only_list_their_own_communities(api, make_user):
    me, other = make_user(), make_user()
    new_community(api, me)
    mine = api.get(f"{API}/users/{me}/communities", headers=bearer(me))
    assert mine.status_code == 200 and len(mine.json()) == 1
    assert api.get(f"{API}/users/{me}/communities", headers=bearer(other)).status_code == 403


# ------------------------------------------------------------------ pedidos
def test_order_creator_and_participant_come_from_the_token(api, make_user):
    admin, member = make_user(), make_user()
    community_id = new_community(api, admin)
    api.post(f"{API}/communities/{community_id}/members", json={"user_id": str(member)}, headers=bearer(admin))
    order_id = new_order(api, admin, community_id)
    assert api.get(f"{API}/orders/{order_id}", headers=bearer(admin)).json()["created_by"] == str(admin)

    joined = api.post(f"{API}/orders/{order_id}/participants", json={"quantity": "3"}, headers=bearer(member))
    assert joined.status_code == 201 and joined.json()["user_id"] == str(member)


def test_nobody_can_join_or_leave_on_behalf_of_someone_else(api, make_user):
    admin, member, attacker = make_user(), make_user(), make_user()
    community_id = new_community(api, admin)
    api.post(f"{API}/communities/{community_id}/members", json={"user_id": str(member)}, headers=bearer(admin))
    api.post(f"{API}/communities/{community_id}/members", json={"user_id": str(attacker)}, headers=bearer(admin))
    order_id = new_order(api, admin, community_id)
    api.post(f"{API}/orders/{order_id}/participants", json={"quantity": "3"}, headers=bearer(member))

    # Intenta inscribir a otro / retirar a otro.
    assert api.post(
        f"{API}/orders/{order_id}/participants",
        json={"user_id": str(member), "quantity": "1"}, headers=bearer(attacker),
    ).status_code == 403
    assert api.delete(f"{API}/orders/{order_id}/participants/{member}", headers=bearer(attacker)).status_code == 403
    participants = api.get(f"{API}/orders/{order_id}/participants", headers=bearer(admin)).json()
    assert [(p["user_id"], p["status"]) for p in participants] == [(str(member), "ACTIVE")]

    assert api.delete(f"{API}/orders/{order_id}/participants/{member}", headers=bearer(member)).status_code == 200


def test_only_creator_or_admin_can_change_the_order_status(api, make_user):
    admin, member = make_user(), make_user()
    community_id = new_community(api, admin)
    api.post(f"{API}/communities/{community_id}/members", json={"user_id": str(member)}, headers=bearer(admin))
    order_id = new_order(api, admin, community_id)

    url = f"{API}/orders/{order_id}/status"
    assert api.patch(url, json={"status": "CLOSED"}, headers=bearer(member)).status_code == 403
    assert api.patch(url, json={"status": "CLOSED", "user_id": str(admin)}, headers=bearer(member)).status_code == 403
    assert api.patch(url, json={"status": "CLOSED"}, headers=bearer(admin)).status_code == 200


# ------------------------------------------------------------------ modo demostración
def test_demo_mode_keeps_the_legacy_body_identity(client, make_user, make_community):
    """`client` usa el override sin validador (= modo demostración)."""
    user = make_user()
    community_id = make_community(members=[(user, CommunityRole.MEMBER)])
    response = client.post(
        f"{API}/orders",
        json={"community_id": str(community_id), "created_by": str(user), "title": "P", "goal_amount": "1", "unit": "KG", "closing_at": future_closing()},
    )
    assert response.status_code == 201


def test_demo_mode_requires_the_identity_in_the_body(client):
    response = client.post(f"{API}/communities/", json={"name": "N", "location": "L"})
    assert response.status_code == 422
    assert "created_by" in response.json()["detail"]


# ------------------------------------------------------------------ configuración de arranque
def _settings(**kw):
    base = dict(database_url="sqlite://", seed_communities=False, demo_users=False,
                demo_admin_user_id=str(uuid4()), demo_member_user_id=str(uuid4()),
                jwt_public_key=PUBLIC, users_service_url="http://users:8000",
                users_client_id="community-shopping", users_client_secret="s3cret")
    base.update(kw)
    return Settings(**base)


def test_valid_configuration_boots():
    _settings().validate_runtime()


@pytest.mark.parametrize(
    "missing",
    [{"jwt_public_key": None}, {"users_service_url": None}, {"users_client_id": None}, {"users_client_secret": None}],
)
def test_incomplete_users_configuration_fails_fast(missing):
    with pytest.raises(RuntimeError, match="Configuración incompleta"):
        _settings(**missing).validate_runtime()


def test_demo_mode_is_refused_in_production():
    with pytest.raises(RuntimeError, match="DEMO_USERS"):
        _settings(demo_users=True, environment="production").validate_runtime()
    _settings(demo_users=True, environment="development").validate_runtime()


def test_this_service_refuses_a_private_key():
    with pytest.raises(RuntimeError, match="NUNCA"):
        _settings(jwt_public_key=PRIVATE).validate_runtime()


def test_wildcard_cors_is_refused_in_production():
    with pytest.raises(RuntimeError, match="CORS"):
        _settings(environment="production", cors_allowed_origins=("*",)).validate_runtime()
    _settings(environment="production", cors_allowed_origins=("https://app.example",)).validate_runtime()


def test_client_secret_can_come_from_a_file(tmp_path):
    secret_file = tmp_path / "secret"
    secret_file.write_text("from-file\n")
    settings = _settings(users_client_secret=None, users_client_secret_file=str(secret_file))
    assert settings.users_secret() == "from-file"
    settings.validate_runtime()


# ------------------------------------------------------------------ el validador es el MISMO que el de Users
def test_security_module_is_in_sync_with_the_users_service_copy():
    from pathlib import Path

    canonical = Path(__file__).resolve().parents[2] / "users" / "app" / "core" / "security.py"
    if not canonical.exists():
        pytest.skip("Users no está junto a este servicio (build aislado)")

    ours = Path(__file__).resolve().parents[1] / "app" / "shared" / "security.py"
    assert ours.read_text() == canonical.read_text(), (
        "app/shared/security.py difiere de users/app/core/security.py: ejecute "
        "`python backend/shared/sync_security.py`"
    )


# ------------------------------------------------------------------ red de seguridad para endpoints futuros
def test_every_registered_api_route_rejects_anonymous_requests(api):
    """Se enumeran las rutas REALES desde el esquema OpenAPI (que aplana los routers anidados):
    un endpoint nuevo sin autenticación hace fallar esta prueba."""
    import re

    checked = 0
    for path_template, operations in app.openapi()["paths"].items():
        if not path_template.startswith("/api/v1"):
            continue
        path = re.sub(r"\{[^}]+\}", lambda _: str(uuid4()), path_template)
        for method in operations:
            response = api.request(method.upper(), path, json={})
            assert response.status_code == 401, f"{method.upper()} {path_template} no exige autenticación"
            checked += 1
    assert checked >= 13   # si baja, la enumeración dejó de ver las rutas
