from __future__ import annotations

import argparse
import os
import stat
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.cli import _create_superuser, _generate_keys
from app.core import keys
from app.core.config import Settings
from tests.conftest import (
    API,
    OTHER_PUBLIC_PEM,
    PASSWORD,
    PRIVATE_PEM,
    PUBLIC_PEM,
    rut_for,
)


def make_settings(**kwargs: object) -> Settings:
    base: dict[str, object] = {"JWT_PRIVATE_KEY": PRIVATE_PEM}
    base.update(kwargs)
    return Settings(_env_file=None, **base)  # type: ignore[arg-type]


def test_deriva_la_clave_publica_desde_la_privada() -> None:
    assert make_settings().public_key_pem.strip() == PUBLIC_PEM.strip()


def test_acepta_pem_en_una_linea_con_saltos_escapados() -> None:
    one_line = PRIVATE_PEM.strip().replace("\n", "\\n")
    assert (
        make_settings(JWT_PRIVATE_KEY=one_line).public_key_pem.strip()
        == PUBLIC_PEM.strip()
    )


def test_acepta_claves_desde_archivo(tmp_path: Path) -> None:
    private, public = tmp_path / "priv.pem", tmp_path / "pub.pem"
    private.write_text(PRIVATE_PEM)
    public.write_text(PUBLIC_PEM)
    settings = Settings(
        _env_file=None,
        JWT_PRIVATE_KEY_PATH=private,
        JWT_PUBLIC_KEY_PATH=public,  # type: ignore[call-arg]
    )
    assert settings.public_key_pem.strip() == PUBLIC_PEM.strip()


def test_rechaza_publica_que_no_corresponde() -> None:
    with pytest.raises(ValidationError):
        make_settings(JWT_PUBLIC_KEY=OTHER_PUBLIC_PEM)


def test_rechaza_ausencia_de_clave_privada() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, JWT_PRIVATE_KEY=None)  # type: ignore[call-arg]


def test_rechaza_clave_que_no_es_pem() -> None:
    with pytest.raises(ValidationError):
        make_settings(JWT_PRIVATE_KEY="not a key")


def test_audiencias_csv_e_incluye_la_propia() -> None:
    settings = make_settings(JWT_AUDIENCES="community-service, orders-service")
    assert settings.JWT_AUDIENCES == [
        "users-service",
        "community-service",
        "orders-service",
    ]


def test_produccion_rechaza_secretos_de_ejemplo_y_cors_comodin() -> None:
    placeholders = {
        "RESET_PASSWORD_TOKEN_SECRET": "change-me-reset-secret-at-least-32-chars",
        "VERIFICATION_TOKEN_SECRET": "change-me-verify-secret-at-least-32-chars",
    }
    with pytest.raises(ValidationError):
        make_settings(ENVIRONMENT="production", **placeholders)
    with pytest.raises(ValidationError):
        make_settings(
            ENVIRONMENT="production",
            RESET_PASSWORD_TOKEN_SECRET="short",
            VERIFICATION_TOKEN_SECRET="b" * 40,
        )
    good = {
        "RESET_PASSWORD_TOKEN_SECRET": "a" * 40,
        "VERIFICATION_TOKEN_SECRET": "b" * 40,
    }
    assert make_settings(ENVIRONMENT="production", **good)
    with pytest.raises(ValidationError):
        make_settings(ENVIRONMENT="production", CORS_ALLOWED_ORIGINS="*", **good)


def test_cors_vacio_por_defecto_y_csv() -> None:
    assert make_settings().CORS_ALLOWED_ORIGINS == []
    assert make_settings(
        CORS_ALLOWED_ORIGINS="https://a.example, https://b.example"
    ).CORS_ALLOWED_ORIGINS == [
        "https://a.example",
        "https://b.example",
    ]


def test_rechaza_rsa_de_menos_de_2048_bits() -> None:
    weak_private, _ = keys.generate_rsa_keypair(1024)
    with pytest.raises(keys.InvalidKeyError):
        keys.load_private_key(weak_private)


def test_generate_keys_crea_pareja_valida_con_permisos_restrictivos(
    tmp_path: Path,
) -> None:
    assert _generate_keys(tmp_path / "keys", 2048) == 0
    private, public = (
        tmp_path / "keys" / "jwt_private.pem",
        tmp_path / "keys" / "jwt_public.pem",
    )
    assert stat.S_IMODE(private.stat().st_mode) == 0o600
    assert keys.keys_match(private.read_text(), public.read_text())
    assert _generate_keys(tmp_path / "keys", 2048) == 1  # no sobrescribe


async def test_cli_create_superuser(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("USERS_SERVICE_ADMIN_PASSWORD", PASSWORD)
    args = argparse.Namespace(
        email="root@example.com",
        rut=rut_for(15_000_000),
        first_name="Root",
        last_name="Admin",
    )
    assert await _create_superuser(args) == 0
    token = (
        await client.post(
            f"{API}/auth/login",
            data={"username": "root@example.com", "password": PASSWORD},
        )
    ).json()["access_token"]
    me = (
        await client.get(
            f"{API}/users/me", headers={"Authorization": f"Bearer {token}"}
        )
    ).json()
    assert me["is_superuser"] is True and me["is_verified"] is True
    assert await _create_superuser(args) == 1  # duplicado
    assert "USERS_SERVICE_ADMIN_PASSWORD" in os.environ


async def test_cors_restrictivo() -> None:
    from app.main import create_app
    from tests.conftest import make_client, settings_with

    app = create_app(settings_with(CORS_ALLOWED_ORIGINS=["https://app.example"]))
    async with make_client(app) as http:
        allowed = await http.options(
            f"{API}/users/me",
            headers={
                "Origin": "https://app.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        denied = await http.options(
            f"{API}/users/me",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "GET",
            },
        )
    assert allowed.headers.get("access-control-allow-origin") == "https://app.example"
    assert "access-control-allow-origin" not in denied.headers
    assert "access-control-allow-credentials" not in allowed.headers


async def test_sin_cors_por_defecto(client: httpx.AsyncClient) -> None:
    response = await client.options(
        f"{API}/users/me",
        headers={
            "Origin": "https://any.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in response.headers


async def test_health(client: httpx.AsyncClient) -> None:
    assert (await client.get("/health")).json() == {"status": "ok"}
    assert (await client.get("/health/ready")).json() == {"status": "ready"}
