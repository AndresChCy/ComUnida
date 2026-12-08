"""Users es un microservicio externo: aquí solo existe su contrato."""

from uuid import uuid4

import pytest

from app.shared.exceptions import PendingFeatureError
from app.shared.users_client import RemoteUsersClient, UsersClient
from tests.conftest import API, FakeUsersClient


def test_mock_and_remote_client_satisfy_the_contract():
    assert isinstance(FakeUsersClient(), UsersClient)
    assert isinstance(RemoteUsersClient(), UsersClient)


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
