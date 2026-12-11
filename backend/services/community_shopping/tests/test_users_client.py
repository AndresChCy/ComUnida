"""Cliente real de Users (`RemoteUsersClient`) contra un Users simulado (MockTransport)."""

import logging
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_users_client
from app.main import app
from app.shared.exceptions import ServiceUnavailableError
from app.shared.users_client import RemoteUsersClient, UsersClient
from tests.conftest import API, FakeUsersClient

SECRET = "super-secret-value-123"


class FakeUsersService:
    """Simula Users: endpoint de token y endpoint de estado, con fallos configurables."""

    def __init__(self):
        self.users: dict = {}
        self.token_calls = 0
        self.status_calls = 0
        self.issued = 0
        self.valid_token = None
        self.token_status = 200
        self.status_override = None          # (code, json) para forzar una respuesta
        self.raise_error: Exception | None = None
        self.requests: list[httpx2.Request] = []

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)

        if self.raise_error:
            raise self.raise_error

        if request.url.path == "/api/v1/auth/service-token":
            self.token_calls += 1
            if self.token_status != 200:
                return httpx2.Response(self.token_status, json={"detail": "INVALID_CLIENT"})
            self.issued += 1
            self.valid_token = f"token-{self.issued}"
            return httpx2.Response(
                200, json={"access_token": self.valid_token, "token_type": "bearer", "expires_in": 600, "scope": "users:read-status"}
            )

        self.status_calls += 1
        if request.headers.get("authorization") != f"Bearer {self.valid_token}":
            return httpx2.Response(401, json={"detail": "UNAUTHORIZED"})
        if self.status_override:
            code, body = self.status_override
            return httpx2.Response(code, json=body) if body is not None else httpx2.Response(code, text="<html>")
        user_id = request.url.path.rsplit("/", 1)[1]
        if user_id not in self.users:
            return httpx2.Response(404, json={"detail": "USER_NOT_FOUND"})
        return httpx2.Response(200, json={"id": user_id, "is_active": self.users[user_id]})


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture()
def users_service():
    return FakeUsersService()


@pytest.fixture()
def clock():
    return Clock()


@pytest.fixture()
def remote(users_service, clock):
    http = httpx2.Client(base_url="http://users:8000", transport=httpx2.MockTransport(users_service.handler))
    return RemoteUsersClient("http://users:8000", "community-shopping", SECRET, http_client=http, clock=clock)


def test_mock_and_remote_client_satisfy_the_contract(remote):
    assert isinstance(FakeUsersClient(), UsersClient)
    assert isinstance(remote, UsersClient)


# ------------------------------------------------------------------ respuestas de Users
def test_active_user(remote, users_service):
    user = uuid4()
    users_service.users[str(user)] = True
    assert remote.is_active_user(user) is True


def test_inactive_user(remote, users_service):
    user = uuid4()
    users_service.users[str(user)] = False
    assert remote.is_active_user(user) is False


def test_unknown_user_is_false(remote):
    assert remote.is_active_user(uuid4()) is False


# ------------------------------------------------------------------ fallos: nunca "no existe"
def test_a_404_that_is_not_user_not_found_is_a_failure_not_a_missing_user(remote, users_service):
    """URL mal configurada / proxy: no debe volver inexistentes a todos los usuarios."""
    users_service.status_override = (404, {"detail": "Not Found"})
    with pytest.raises(ServiceUnavailableError):
        remote.is_active_user(uuid4())


@pytest.mark.parametrize(
    "override",
    [(500, {"detail": "boom"}), (503, {"detail": "x"}), (403, {"detail": "FORBIDDEN"}), (200, None), (200, {"is_active": "yes"}), (200, {})],
)
def test_unexpected_responses_raise_service_unavailable(remote, users_service, override):
    users_service.status_override = override
    with pytest.raises(ServiceUnavailableError):
        remote.is_active_user(uuid4())


@pytest.mark.parametrize("error", [httpx2.ConnectError("down"), httpx2.ReadTimeout("slow")])
def test_network_errors_raise_service_unavailable(remote, users_service, error):
    users_service.raise_error = error
    with pytest.raises(ServiceUnavailableError):
        remote.is_active_user(uuid4())


def test_rejected_service_credentials_raise_service_unavailable(remote, users_service):
    users_service.token_status = 401
    with pytest.raises(ServiceUnavailableError):
        remote.is_active_user(uuid4())


# ------------------------------------------------------------------ token de servicio
def test_token_request_uses_client_credentials_with_minimal_scope(remote, users_service):
    remote.is_active_user(uuid4())
    token_request = next(r for r in users_service.requests if r.url.path.endswith("/service-token"))
    body = token_request.content.decode()
    assert "grant_type=client_credentials" in body
    assert "client_id=community-shopping" in body
    assert "scope=users%3Aread-status" in body or "scope=users:read-status" in body
    status_request = users_service.requests[-1]
    assert status_request.headers["authorization"] == f"Bearer {users_service.valid_token}"


def test_token_is_reused_until_it_is_about_to_expire(remote, users_service, clock):
    for _ in range(3):
        remote.is_active_user(uuid4())
    assert users_service.token_calls == 1

    clock.now += 600 - 31          # aún dentro del margen
    remote.is_active_user(uuid4())
    assert users_service.token_calls == 1

    clock.now += 2                 # dentro del margen de renovación (30 s)
    remote.is_active_user(uuid4())
    assert users_service.token_calls == 2


def test_a_revoked_token_is_renewed_once_and_the_call_is_retried(remote, users_service):
    user = uuid4()
    users_service.users[str(user)] = True
    remote.is_active_user(user)
    users_service.valid_token = "rotated-on-the-server"     # el token en caché deja de valer
    users_service.issued = 99                               # el próximo que emita será válido

    assert remote.is_active_user(user) is True
    assert users_service.token_calls == 2


def test_it_does_not_loop_if_the_new_token_is_also_rejected(remote, users_service):
    users_service.status_override = (401, {"detail": "UNAUTHORIZED"})
    with pytest.raises(ServiceUnavailableError):
        remote.is_active_user(uuid4())
    assert users_service.status_calls == 2   # una vez + un reintento, no más


def test_secrets_and_tokens_are_never_logged(remote, users_service, caplog):
    caplog.set_level(logging.DEBUG)
    users_service.status_override = (500, {"detail": "boom"})
    with pytest.raises(ServiceUnavailableError):
        remote.is_active_user(uuid4())
    users_service.raise_error = httpx2.ConnectError("down")
    with pytest.raises(ServiceUnavailableError):
        remote.is_active_user(uuid4())
    assert SECRET not in caplog.text and "token-1" not in caplog.text


# ------------------------------------------------------------------ dentro de la API
@pytest.fixture()
def api_with_remote_users(session_factory, remote):
    from app.dependencies import get_db
    from app.shared.auth import get_token_validator
    from tests.conftest import _override_db

    app.dependency_overrides[get_db] = _override_db(session_factory)
    app.dependency_overrides[get_token_validator] = lambda: None
    app.dependency_overrides[get_users_client] = lambda: remote
    yield TestClient(app)
    app.dependency_overrides.clear()


def _create_community(http, creator):
    return http.post(
        f"{API}/communities/",
        json={"name": "Vecinos", "location": "Concepción", "created_by": str(creator)},
    )


def test_api_returns_503_when_users_is_down_and_creates_nothing(api_with_remote_users, users_service):
    users_service.raise_error = httpx2.ConnectError("down")
    response = _create_community(api_with_remote_users, uuid4())
    assert response.status_code == 503
    users_service.raise_error = None
    users_service.users = {}
    assert api_with_remote_users.get(f"{API}/communities/").json() == []


def test_api_returns_404_for_a_user_that_really_does_not_exist(api_with_remote_users):
    response = _create_community(api_with_remote_users, uuid4())
    assert (response.status_code, response.json()["detail"]) == (404, "User not found")


def test_api_works_end_to_end_with_a_real_remote_client(api_with_remote_users, users_service):
    user = uuid4()
    users_service.users[str(user)] = True
    response = _create_community(api_with_remote_users, user)
    assert response.status_code == 201
    assert response.json()["created_by"] == str(user)
