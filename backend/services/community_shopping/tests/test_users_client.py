"""Users es un microservicio externo: aquí solo existe su contrato."""

from uuid import uuid4

import pytest

from app.dependencies import get_users_client
from app.shared.config import get_settings
from app.shared.exceptions import PendingFeatureError
from app.shared.users_client import RemoteUsersClient, StubUsersClient, UsersClient
from tests.conftest import API, FakeUsersClient


def test_mock_and_remote_client_satisfy_the_contract():
    assert isinstance(FakeUsersClient(), UsersClient)
    assert isinstance(RemoteUsersClient(), UsersClient)
    assert isinstance(StubUsersClient(), UsersClient)


def test_remote_client_is_not_implemented_yet():
    with pytest.raises(PendingFeatureError):
        RemoteUsersClient().is_active_user(uuid4())


def test_real_composition_reports_501_without_users_integration(plain_client):
    response = plain_client.post(
        f"{API}/orders",
        json={
            "community_id": str(uuid4()),
            "created_by": str(uuid4()),
            "title": "Pedido",
            "goal_amount": "10",
            "unit": "KG",
        },
    )

    assert response.status_code == 501


# --- Modo de desarrollo (USERS_SERVICE_MODE) ---------------------------------

@pytest.fixture()
def users_mode(monkeypatch):
    """Cambia USERS_SERVICE_MODE y limpia la caché de configuración."""

    def _set(mode: str) -> None:
        monkeypatch.setenv("USERS_SERVICE_MODE", mode)
        get_settings.cache_clear()

    yield _set

    monkeypatch.undo()
    get_settings.cache_clear()


def test_stub_client_accepts_any_user():
    assert StubUsersClient().is_active_user(uuid4()) is True


def test_remote_mode_is_the_default(users_mode):
    users_mode("remote")

    assert isinstance(get_users_client(), RemoteUsersClient)


def test_stub_mode_selects_the_stub_client(users_mode):
    users_mode("stub")

    assert isinstance(get_users_client(), StubUsersClient)


def test_invalid_mode_fails_loudly(users_mode):
    users_mode("banana")

    with pytest.raises(RuntimeError, match="USERS_SERVICE_MODE"):
        get_users_client()


def test_real_composition_works_end_to_end_in_stub_mode(plain_client, users_mode):
    """Con el stub, la composición real (sin mocks) ya no responde 501."""
    users_mode("stub")
    admin = str(uuid4())

    created = plain_client.post(
        f"{API}/communities/",
        json={"name": "Demo", "location": "Concepción", "created_by": admin},
    )

    assert created.status_code == 201

    listed = plain_client.get(f"{API}/users/{admin}/communities")

    assert [c["id"] for c in listed.json()] == [created.json()["id"]]
