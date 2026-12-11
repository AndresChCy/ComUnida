"""Autenticación servicio-a-servicio: lo que Community/Orders usan para hablar con Users."""

from __future__ import annotations

import uuid

import httpx
import jwt
import pytest
from sqlalchemy import select

from app.core.security import JWTValidator, TokenValidationError
from app.db.database import get_sessionmaker
from app.models.service_client import ServiceClient
from tests.conftest import API, PUBLIC_PEM

TOKEN_URL = f"{API}/auth/service-token"


def creds(name: str, secret: str, **extra: str) -> dict[str, str]:
    return {
        "grant_type": "client_credentials",
        "client_id": name,
        "client_secret": secret,
        **extra,
    }


# ------------------------------------------------------------------ emisión del token
async def test_client_credentials_emite_token_de_servicio(
    client: httpx.AsyncClient, make_service_client
) -> None:
    name, secret = await make_service_client(("users:read-status", "erasure:read-feed"))
    response = await client.post(TOKEN_URL, data=creds(name, secret))
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 600
    assert body["scope"] == "erasure:read-feed users:read-status"

    payload = jwt.decode(body["access_token"], options={"verify_signature": False})
    assert payload["token_use"] == "service"
    assert payload["aud"] == ["users-service"]  # NO sirve en otros microservicios
    assert payload["iss"] == "users-service"
    assert set(payload) == {
        "iss",
        "sub",
        "aud",
        "iat",
        "exp",
        "jti",
        "scope",
        "token_use",
    }
    # Verificable solo con la clave pública, como cualquier JWT del sistema.
    assert JWTValidator(
        PUBLIC_PEM, issuer="users-service", audience="users-service"
    ).validate(body["access_token"])


async def test_scope_solicitado_debe_ser_subconjunto(
    client: httpx.AsyncClient, make_service_client
) -> None:
    name, secret = await make_service_client(("users:read-status",))
    ok = await client.post(
        TOKEN_URL, data=creds(name, secret, scope="users:read-status")
    )
    assert ok.status_code == 200 and ok.json()["scope"] == "users:read-status"
    denied = await client.post(
        TOKEN_URL, data=creds(name, secret, scope="erasure:read-feed")
    )
    assert (denied.status_code, denied.json()["detail"]) == (400, "INVALID_SCOPE")


async def test_credenciales_invalidas_son_indistinguibles(
    client: httpx.AsyncClient, make_service_client
) -> None:
    name, secret = await make_service_client()
    wrong_secret = await client.post(TOKEN_URL, data=creds(name, "x" * 40))
    unknown = await client.post(TOKEN_URL, data=creds("no-existe", secret))
    assert wrong_secret.status_code == unknown.status_code == 401
    assert wrong_secret.json() == unknown.json() == {"detail": "INVALID_CLIENT"}


async def test_tipo_de_grant_no_soportado(
    client: httpx.AsyncClient, make_service_client
) -> None:
    name, secret = await make_service_client()
    response = await client.post(
        TOKEN_URL, data={**creds(name, secret), "grant_type": "password"}
    )
    assert (response.status_code, response.json()["detail"]) == (
        400,
        "UNSUPPORTED_GRANT_TYPE",
    )


async def test_cliente_deshabilitado_no_obtiene_token_ni_usa_el_que_ya_tenia(
    client: httpx.AsyncClient, make_service_client, register
) -> None:
    from app.services import service_client_service

    name, secret = await make_service_client()
    token = (await client.post(TOKEN_URL, data=creds(name, secret))).json()[
        "access_token"
    ]
    headers = {"Authorization": f"Bearer {token}"}
    user = await register()
    assert (
        await client.get(f"{API}/internal/users/{user.id}", headers=headers)
    ).status_code == 200

    async with get_sessionmaker()() as session:
        await service_client_service.set_active(session, name, False)

    assert (await client.post(TOKEN_URL, data=creds(name, secret))).status_code == 401
    # El token emitido antes deja de valer YA (se revalida el cliente en BD en cada llamada).
    assert (
        await client.get(f"{API}/internal/users/{user.id}", headers=headers)
    ).status_code == 401


async def test_rotar_secreto_invalida_el_anterior(
    client: httpx.AsyncClient, make_service_client
) -> None:
    from app.services import service_client_service

    name, old = await make_service_client()
    async with get_sessionmaker()() as session:
        _, new = await service_client_service.rotate_secret(session, name)
    assert (await client.post(TOKEN_URL, data=creds(name, old))).status_code == 401
    assert (await client.post(TOKEN_URL, data=creds(name, new))).status_code == 200


async def test_el_secreto_se_guarda_hasheado(make_service_client) -> None:
    name, secret = await make_service_client()
    async with get_sessionmaker()() as session:
        stored = (
            await session.execute(
                select(ServiceClient).where(ServiceClient.name == name)
            )
        ).scalar_one()
    assert secret not in stored.secret_hash and stored.secret_hash.startswith("$argon2")


# ------------------------------------------------------------------ endpoint de estado
async def test_estado_de_usuario_devuelve_solo_id_e_is_active(
    client: httpx.AsyncClient, register, service_headers, admin
) -> None:
    user, adm, headers = await register(), await admin(), await service_headers()
    response = await client.get(f"{API}/internal/users/{user.id}", headers=headers)
    assert response.status_code == 200
    assert response.json() == {
        "id": user.id,
        "is_active": True,
    }  # sin RUT, correo ni nombre

    await client.delete(f"{API}/users/{user.id}", headers=adm.headers)  # desactivar
    assert (
        await client.get(f"{API}/internal/users/{user.id}", headers=headers)
    ).json()["is_active"] is False


async def test_estado_de_usuario_inexistente_es_404(
    client: httpx.AsyncClient, service_headers
) -> None:
    response = await client.get(
        f"{API}/internal/users/{uuid.uuid4()}", headers=await service_headers()
    )
    assert (response.status_code, response.json()["detail"]) == (404, "USER_NOT_FOUND")


async def test_estado_de_usuario_exige_token_de_servicio_con_scope(
    client: httpx.AsyncClient, register, service_headers
) -> None:
    user = await register()
    url = f"{API}/internal/users/{user.id}"
    assert (await client.get(url)).status_code == 401
    # Un token de USUARIO no sirve en endpoints de servicio, ni siquiera el propio.
    assert (await client.get(url, headers=user.headers)).status_code == 401
    assert (
        await client.get(url, headers={"Authorization": "Bearer basura"})
    ).status_code == 401
    # Un cliente sin el scope: 403.
    assert (
        await client.get(url, headers=await service_headers(("erasure:read-feed",)))
    ).status_code == 403


async def test_quitar_un_scope_surte_efecto_inmediato(
    client: httpx.AsyncClient, register, make_service_client
) -> None:
    name, secret = await make_service_client(("users:read-status", "erasure:read-feed"))
    token = (await client.post(TOKEN_URL, data=creds(name, secret))).json()[
        "access_token"
    ]
    headers = {"Authorization": f"Bearer {token}"}
    user = await register()
    url = f"{API}/internal/users/{user.id}"
    assert (await client.get(url, headers=headers)).status_code == 200

    async with get_sessionmaker()() as session:
        row = (
            await session.execute(
                select(ServiceClient).where(ServiceClient.name == name)
            )
        ).scalar_one()
        row.scopes = "erasure:read-feed"
        await session.commit()
    assert (await client.get(url, headers=headers)).status_code == 403


# ------------------------------------------------------------------ aislamiento entre tipos de token
async def test_token_de_servicio_no_sirve_como_usuario(
    client: httpx.AsyncClient, service_headers
) -> None:
    headers = await service_headers()
    assert (await client.get(f"{API}/users/me", headers=headers)).status_code == 401
    assert (await client.get(f"{API}/roles", headers=headers)).status_code == 401


async def test_token_de_servicio_no_es_aceptado_por_otros_microservicios(
    service_headers,
) -> None:
    token = (await service_headers())["Authorization"].split()[1]
    community = JWTValidator(
        PUBLIC_PEM, issuer="users-service", audience="community-service"
    )
    with pytest.raises(TokenValidationError):
        community.validate(token)


# ------------------------------------------------------------------ feed de supresiones
async def test_feed_acepta_service_client_con_scope(
    client: httpx.AsyncClient, service_headers
) -> None:
    ok = await client.get(
        f"{API}/privacy/erasures", headers=await service_headers(("erasure:read-feed",))
    )
    assert (ok.status_code, ok.json()) == (200, [])
    only_status = await client.get(
        f"{API}/privacy/erasures", headers=await service_headers()
    )
    assert only_status.status_code == 403
    assert (await client.get(f"{API}/privacy/erasures")).status_code == 401


async def test_service_client_con_feed_no_puede_gestionar_solicitudes(
    client: httpx.AsyncClient, service_headers
) -> None:
    headers = await service_headers(("erasure:read-feed", "users:read-status"))
    assert (
        await client.get(f"{API}/privacy/erasure-requests", headers=headers)
    ).status_code == 401


# ------------------------------------------------------------------ CLI
async def test_cli_gestiona_service_clients(client: httpx.AsyncClient, capsys) -> None:
    import argparse

    from app.cli import _service_client

    def ns(command: str, **kw: object) -> argparse.Namespace:
        return argparse.Namespace(command=command, **kw)

    assert (
        await _service_client(
            ns(
                "create-service-client",
                name="community-shopping",
                scope=["users:read-status"],
            )
        )
        == 0
    )
    out = capsys.readouterr().out
    secret = out.split("client_secret=")[1].split()[0]
    assert "client_id=community-shopping" in out
    assert (
        await client.post(TOKEN_URL, data=creds("community-shopping", secret))
    ).status_code == 200

    assert (
        await _service_client(
            ns(
                "create-service-client",
                name="community-shopping",
                scope=["users:read-status"],
            )
        )
        == 1
    )
    assert (
        await _service_client(
            ns("create-service-client", name="otro", scope=["inventado"])
        )
        == 1
    )
    assert (
        await _service_client(
            ns("create-service-client", name="Bad Name", scope=["users:read-status"])
        )
        == 1
    )
    assert (
        await _service_client(ns("disable-service-client", name="community-shopping"))
        == 0
    )
    assert (
        await client.post(TOKEN_URL, data=creds("community-shopping", secret))
    ).status_code == 401
    assert (
        await _service_client(ns("enable-service-client", name="community-shopping"))
        == 0
    )
    assert (
        await client.post(TOKEN_URL, data=creds("community-shopping", secret))
    ).status_code == 200
    assert await _service_client(ns("rotate-service-secret", name="inexistente")) == 1
