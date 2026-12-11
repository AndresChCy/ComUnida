"""POST /payments exige el JWT de Users y paga el usuario del token; /payments/return es público."""

import time
from uuid import UUID, uuid4

import pytest

from app.shared.config import Settings, get_settings
from tests.conftest import API, FRONTEND, PRIVATE, bearer, make_token

ORDER = str(uuid4())


def _post(client, headers=None, **body):
    return client.post(f"{API}/payments", json={"order_id": ORDER, **body}, headers=headers or {})


def test_payment_requires_a_token(client, orders):
    response = _post(client)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert orders.prepared == []


@pytest.mark.parametrize(
    "headers",
    [
        {"Authorization": "Bearer no-es-un-jwt"},
        {"Authorization": "Basic abc"},
        {"Authorization": f"Bearer {make_token(uuid4(), exp=int(time.time()) - 10)}"},   # vencido
        {"Authorization": f"Bearer {make_token(uuid4(), aud='community-service')}"},      # otra audiencia
        {"Authorization": f"Bearer {make_token(uuid4(), iss='otro')}"},                   # otro emisor
        {"Authorization": f"Bearer {make_token(uuid4(), key='secreto' * 8, alg='HS256')}"},  # HS256
    ],
)
def test_invalid_tokens_are_rejected(client, orders, headers):
    assert _post(client, headers).status_code == 401
    assert orders.prepared == []


def test_the_payer_is_the_user_of_the_token(client, orders, tbk):
    user = uuid4()

    response = _post(client, bearer(user))

    assert response.status_code == 201, response.text
    assert orders.prepared == [(UUID(ORDER), user)]
    assert tbk.created[0]["session_id"] == str(user)


def test_deprecated_user_id_may_only_match_the_token(client, orders):
    user = uuid4()

    assert _post(client, bearer(user), user_id=str(user)).status_code == 201

    mismatch = _post(client, bearer(user), user_id=str(uuid4()))
    assert mismatch.status_code == 403
    assert len(orders.prepared) == 1


def test_return_from_transbank_needs_no_token(client):
    response = client.post(f"{API}/payments/return", data={"TBK_ORDEN_COMPRA": "desconocida"}, follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"].startswith(FRONTEND)


def test_runtime_validation_requires_the_public_key_and_the_internal_secret(tmp_path):
    base = dict(
        database_url="sqlite://", transbank_base_url="x", transbank_commerce_code="x", transbank_api_secret="x",
        public_api_url="x", frontend_url="x", orders_service_url="x", orders_service_timeout=5.0,
    )

    with pytest.raises(RuntimeError, match="JWT_PUBLIC_KEY.*INTERNAL_API_TOKEN"):
        Settings(**base, internal_api_token="").validate_runtime()

    with pytest.raises(RuntimeError, match="clave privada"):
        Settings(**base, internal_api_token="s", jwt_public_key=PRIVATE).validate_runtime()

    with pytest.raises(RuntimeError, match="CORS"):
        Settings(
            **base, internal_api_token="s", jwt_public_key="-----BEGIN PUBLIC KEY-----\nx\n-----END PUBLIC KEY-----",
            environment="production", cors_allowed_origins=("*",),
        ).validate_runtime()

    secret = tmp_path / "secret"
    secret.write_text("desde-archivo\n")
    settings = Settings(**base, internal_api_token="", internal_api_token_file=str(secret))
    assert settings.internal_token() == "desde-archivo"
