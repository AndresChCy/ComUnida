"""Validación de JWT RS256: la comprobamos como lo haría OTRO microservicio, usando
exclusivamente la clave pública, y también dentro del propio Users Service."""

from __future__ import annotations

import time
import uuid

import httpx
import jwt
import pytest
from fastapi import Depends, FastAPI

from app.core.security import (
    JWTValidator,
    TokenClaims,
    TokenValidationError,
    build_bearer_dependency,
)
from tests.conftest import API, OTHER_PRIVATE_PEM, PUBLIC_PEM, make_client
from tests.helpers import claims, forge_alg_none, forge_hs256_with_public_key, sign

COMMUNITY = JWTValidator(
    PUBLIC_PEM, issuer="users-service", audience="community-service"
)


# ------------------------------------------------------------- token emitido por el servicio
async def test_login_emite_jwt_rs256_verificable_solo_con_clave_publica(
    client, register
) -> None:
    account = await register()

    header = jwt.get_unverified_header(account.token)
    assert header["alg"] == "RS256"
    assert header["kid"] == "test-key-1"

    # Un consumidor (Community Service) valida SOLO con la clave pública.
    parsed = COMMUNITY.validate(account.token)
    assert str(parsed.user_id) == account.id
    assert parsed.issuer == "users-service"
    assert set(parsed.audiences) == {
        "users-service",
        "community-service",
        "orders-service",
    }
    assert (parsed.expires_at - parsed.issued_at).total_seconds() == 1800
    assert parsed.token_id

    orders = JWTValidator(PUBLIC_PEM, issuer="users-service", audience="orders-service")
    assert orders.validate(account.token).user_id == parsed.user_id


async def test_jwt_no_contiene_datos_personales(register) -> None:
    account = await register()
    payload = jwt.decode(account.token, options={"verify_signature": False})
    assert set(payload) == {"iss", "sub", "aud", "iat", "exp", "jti"}
    assert (
        account.rut not in account.token
    )  # el payload va en base64, pero no debe aparecer
    for forbidden in ("rut", "email", "first_name", "last_name", "phone", "roles"):
        assert forbidden not in payload


def test_el_validador_rechaza_una_clave_privada() -> None:
    from tests.conftest import PRIVATE_PEM

    with pytest.raises(ValueError):
        JWTValidator(PRIVATE_PEM, issuer="users-service", audience="community-service")


# ------------------------------------------------------------- rechazos (spec §12)
def test_acepta_token_valido() -> None:
    token = sign(claims())
    assert COMMUNITY.validate(token).issuer == "users-service"


def test_rechaza_firma_alterada_payload_modificado() -> None:
    header, _, signature = sign(claims()).split(".")
    import json

    from tests.helpers import b64

    forged_payload = b64(json.dumps(claims(sub=str(uuid.uuid4()))).encode())
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(f"{header}.{forged_payload}.{signature}")


def test_rechaza_firma_con_otra_clave_privada() -> None:
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(sign(claims(), key=OTHER_PRIVATE_PEM))


def test_rechaza_token_expirado() -> None:
    now = int(time.time())
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(sign(claims(iat=now - 7200, exp=now - 3600)))


def test_rechaza_audiencia_incorrecta() -> None:
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(sign(claims(aud=["orders-service"])))


def test_rechaza_emisor_incorrecto() -> None:
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(sign(claims(iss="evil-service")))


def test_rechaza_algoritmo_hs256_con_clave_publica_como_secreto() -> None:
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(forge_hs256_with_public_key(claims(), PUBLIC_PEM))


def test_rechaza_alg_none() -> None:
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(forge_alg_none(claims()))


def test_rechaza_otro_algoritmo_asimetrico() -> None:
    from tests.conftest import PRIVATE_PEM

    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(sign(claims(), key=PRIVATE_PEM, alg="RS384"))


@pytest.mark.parametrize("missing", ["sub", "exp", "iat", "iss", "aud"])
def test_rechaza_claims_obligatorios_ausentes(missing: str) -> None:
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(sign(claims(**{missing: None})))


def test_rechaza_sub_que_no_es_uuid() -> None:
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(sign(claims(sub="12345678-5")))


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "Bearer x"])
def test_rechaza_basura(garbage: str) -> None:
    with pytest.raises(TokenValidationError):
        COMMUNITY.validate(garbage)


# ------------------------------------------------------------- dependencia en un consumidor
@pytest.fixture
def consumer_app() -> FastAPI:
    """Mini 'Community Service': solo conoce la clave pública."""
    app = FastAPI()
    current_claims = build_bearer_dependency(COMMUNITY)

    @app.get("/communities")
    async def communities(
        claims: TokenClaims = Depends(current_claims),
    ) -> dict[str, str]:
        return {"user_id": str(claims.user_id)}

    return app


async def test_consumidor_acepta_token_de_users_service(consumer_app, register) -> None:
    account = await register()
    async with make_client(consumer_app) as http:
        response = await http.get("/communities", headers=account.headers)
    assert response.status_code == 200
    assert response.json() == {"user_id": account.id}


@pytest.mark.parametrize(
    "token",
    [
        sign(claims(), key=OTHER_PRIVATE_PEM),
        sign(claims(exp=int(time.time()) - 10, iat=int(time.time()) - 100)),
        sign(claims(aud=["orders-service"])),
        sign(claims(iss="other")),
        forge_alg_none(claims()),
        "garbage",
    ],
)
async def test_consumidor_responde_401_ante_token_invalido(
    consumer_app, token: str
) -> None:
    async with make_client(consumer_app) as http:
        response = await http.get(
            "/communities", headers={"Authorization": f"Bearer {token}"}
        )
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_consumidor_responde_401_sin_token(consumer_app) -> None:
    async with make_client(consumer_app) as http:
        assert (await http.get("/communities")).status_code == 401


# ------------------------------------------------------------- dentro de Users Service
async def test_users_service_rechaza_token_para_otra_audiencia(
    client: httpx.AsyncClient, register
) -> None:
    account = await register()
    token = sign(claims(sub=account.id, aud=["community-service"]))
    response = await client.get(
        f"{API}/users/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401


async def test_users_service_rechaza_firma_ajena_y_expirado(
    client: httpx.AsyncClient, register
) -> None:
    account = await register()
    now = int(time.time())
    for token in (
        sign(claims(sub=account.id), key=OTHER_PRIVATE_PEM),
        sign(claims(sub=account.id, iat=now - 7200, exp=now - 3600)),
        sign(claims(sub=account.id, iss="evil")),
        forge_hs256_with_public_key(claims(sub=account.id), PUBLIC_PEM),
    ):
        response = await client.get(
            f"{API}/users/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 401


async def test_users_service_rechaza_sub_inexistente(client: httpx.AsyncClient) -> None:
    token = sign(claims())  # firmado correctamente pero el usuario no existe
    response = await client.get(
        f"{API}/users/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401
