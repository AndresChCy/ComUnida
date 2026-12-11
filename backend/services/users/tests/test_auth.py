from __future__ import annotations

import httpx
import pytest

from app.core.config import get_settings
from app.main import create_app
from app.services.notifier import get_notifier
from tests.conftest import API, PASSWORD, make_client, rut_for, settings_with


def payload(n: int = 12_345_678, **overrides: object) -> dict[str, object]:
    return {
        "email": f"person{n}@example.com",
        "password": PASSWORD,
        "rut": rut_for(n),
        "first_name": "Ana",
        "last_name": "Pérez",
        **overrides,
    }


# ------------------------------------------------------------------ registro
async def test_registro_exitoso(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register", json=payload(phone="+56 9 1234 5678")
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "person12345678@example.com"
    assert body["is_active"] is True
    assert body["is_verified"] is False
    # Respuesta pública: sin RUT, teléfono, flags privilegiados ni hash.
    assert set(body) == {
        "id",
        "email",
        "first_name",
        "last_name",
        "is_active",
        "is_verified",
    }


async def test_registro_normaliza_email_y_rut(client: httpx.AsyncClient, admin) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json=payload(
            email="  Ana.Perez@Example.COM ",
            rut="12.345.678-5",
            phone="(+56) 9-1234-5678",
        ),
    )
    assert response.status_code == 201
    adm = await admin()
    stored = (
        await client.get(f"{API}/users/{response.json()['id']}", headers=adm.headers)
    ).json()
    assert stored["email"] == "ana.perez@example.com"
    assert stored["rut"] == "12345678-5"
    assert stored["phone"] == "+56912345678"


async def test_registro_ignora_campos_privilegiados(
    client: httpx.AsyncClient, admin
) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json=payload(is_superuser=True, is_verified=True, is_active=False),
    )
    assert response.status_code == 201
    adm = await admin()
    user = (
        await client.get(f"{API}/users/{response.json()['id']}", headers=adm.headers)
    ).json()
    assert (user["is_superuser"], user["is_verified"], user["is_active"]) == (
        False,
        False,
        True,
    )


async def test_registro_email_duplicado(client: httpx.AsyncClient) -> None:
    assert (
        await client.post(f"{API}/auth/register", json=payload(11_111_111))
    ).status_code == 201
    response = await client.post(
        f"{API}/auth/register",
        json=payload(22_222_222, email="PERSON11111111@example.com"),  # distinto case
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "REGISTER_USER_ALREADY_EXISTS"


async def test_registro_rut_duplicado_aunque_cambie_el_formato(
    client: httpx.AsyncClient,
) -> None:
    assert (
        await client.post(f"{API}/auth/register", json=payload(12_345_678))
    ).status_code == 201
    response = await client.post(
        f"{API}/auth/register",
        json=payload(22_222_222, rut="12.345.678-5"),
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "USER_RUT_ALREADY_EXISTS"


@pytest.mark.parametrize("rut", ["12.345.678-9", "abc", "1-9", "12345678", ""])
async def test_registro_rut_invalido(client: httpx.AsyncClient, rut: str) -> None:
    response = await client.post(f"{API}/auth/register", json=payload(rut=rut))
    assert response.status_code == 422
    assert any(err["loc"][-1] == "rut" for err in response.json()["detail"])


async def test_error_de_validacion_no_devuelve_el_valor_enviado(
    client: httpx.AsyncClient,
) -> None:
    secret = "Sup3r-Secret-Value!"
    response = await client.post(
        f"{API}/auth/register", json=payload(rut="bad", password=secret)
    )
    assert response.status_code == 422
    assert secret not in response.text
    assert "input" not in response.text


@pytest.mark.parametrize(
    ("password", "fragment"),
    [("short", "at least"), ("person1@example.com", "e-mail")],
)
async def test_registro_politica_de_contrasena(
    client: httpx.AsyncClient, password: str, fragment: str
) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json=payload(1_000_001, email="person1@example.com", password=password),
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "REGISTER_INVALID_PASSWORD"
    assert fragment in response.json()["detail"]["reason"]


async def test_registro_rechaza_contrasena_demasiado_larga(
    client: httpx.AsyncClient,
) -> None:
    """Se corta en el esquema (422) antes de hashear: evita DoS por contraseñas enormes."""
    response = await client.post(
        f"{API}/auth/register", json=payload(password="x" * 129)
    )
    assert response.status_code == 422


# ------------------------------------------------------------------ login
async def test_login_exitoso(client: httpx.AsyncClient, register) -> None:
    account = await register()
    response = await client.post(
        f"{API}/auth/login", data={"username": account.email, "password": PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


async def test_login_con_email_en_otro_case(
    client: httpx.AsyncClient, register
) -> None:
    account = await register()
    response = await client.post(
        f"{API}/auth/login",
        data={"username": account.email.upper(), "password": PASSWORD},
    )
    assert response.status_code == 200


@pytest.mark.parametrize("which", ["password", "email"])
async def test_login_credenciales_incorrectas(
    client: httpx.AsyncClient, register, which: str
) -> None:
    account = await register()
    data = {"username": account.email, "password": PASSWORD}
    data["password" if which == "password" else "username"] = (
        "Wrong-password-1!" if which == "password" else "nobody@example.com"
    )
    response = await client.post(f"{API}/auth/login", data=data)
    assert response.status_code == 400
    assert response.json()["detail"] == "LOGIN_BAD_CREDENTIALS"


async def test_login_exige_correo_verificado_si_esta_configurado(notifier) -> None:
    app = create_app(settings_with(REQUIRE_EMAIL_VERIFICATION=True))
    app.dependency_overrides[get_notifier] = lambda: notifier
    async with make_client(app) as http:
        reg = await http.post(f"{API}/auth/register", json=payload())
        assert reg.status_code == 201
        login = {"username": payload()["email"], "password": PASSWORD}
        denied = await http.post(f"{API}/auth/login", data=login)
        assert denied.status_code == 400
        assert denied.json()["detail"] == "LOGIN_USER_NOT_VERIFIED"

        token = notifier.verifications[-1][1]
        assert (
            await http.post(f"{API}/auth/verify", json={"token": token})
        ).status_code == 200
        assert (await http.post(f"{API}/auth/login", data=login)).status_code == 200


# ------------------------------------------------------------------ logout
async def test_logout_no_invalida_un_jwt_stateless(
    client: httpx.AsyncClient, register
) -> None:
    """Documenta una limitación conocida: el access token sigue siendo válido hasta ``exp``."""
    account = await register()
    assert (
        await client.post(f"{API}/auth/logout", headers=account.headers)
    ).status_code == 204
    assert (
        await client.get(f"{API}/users/me", headers=account.headers)
    ).status_code == 200


async def test_logout_requiere_autenticacion(client: httpx.AsyncClient) -> None:
    assert (await client.post(f"{API}/auth/logout")).status_code == 401


# ------------------------------------------------------------------ recuperación de contraseña
async def test_recuperacion_y_restablecimiento_de_contrasena(
    client: httpx.AsyncClient, register, notifier
) -> None:
    account = await register()
    response = await client.post(
        f"{API}/auth/forgot-password", json={"email": account.email}
    )
    assert response.status_code == 202
    user_id, token = notifier.resets[-1]
    assert str(user_id) == account.id

    new_password = "Brand-New-Passw0rd!"
    reset = await client.post(
        f"{API}/auth/reset-password", json={"token": token, "password": new_password}
    )
    assert reset.status_code == 200

    old = await client.post(
        f"{API}/auth/login", data={"username": account.email, "password": PASSWORD}
    )
    new = await client.post(
        f"{API}/auth/login", data={"username": account.email, "password": new_password}
    )
    assert old.status_code == 400
    assert new.status_code == 200

    # El token es de un solo uso.
    again = await client.post(
        f"{API}/auth/reset-password",
        json={"token": token, "password": "Another-Passw0rd!!"},
    )
    assert again.status_code == 400
    assert again.json()["detail"] == "RESET_PASSWORD_BAD_TOKEN"


async def test_forgot_password_no_revela_si_el_correo_existe(
    client: httpx.AsyncClient, notifier
) -> None:
    response = await client.post(
        f"{API}/auth/forgot-password", json={"email": "ghost@example.com"}
    )
    assert response.status_code == 202
    assert notifier.resets == []


async def test_reset_con_token_invalido_o_contrasena_debil(
    client: httpx.AsyncClient, register, notifier
) -> None:
    account = await register()
    bad = await client.post(
        f"{API}/auth/reset-password", json={"token": "nope", "password": PASSWORD}
    )
    assert bad.status_code == 400
    await client.post(f"{API}/auth/forgot-password", json={"email": account.email})
    weak = await client.post(
        f"{API}/auth/reset-password",
        json={"token": notifier.resets[-1][1], "password": "weak"},
    )
    assert weak.status_code == 400
    # El reset no pasa por nuestro esquema: el límite lo aplica el UserManager.
    too_long = await client.post(
        f"{API}/auth/reset-password",
        json={"token": notifier.resets[-1][1], "password": "x" * 129},
    )
    assert too_long.status_code == 400
    assert "at most" in too_long.json()["detail"]["reason"]


# ------------------------------------------------------------------ verificación de correo
async def test_verificacion_de_correo(
    client: httpx.AsyncClient, register, notifier
) -> None:
    account = await register()
    assert (await client.get(f"{API}/users/me", headers=account.headers)).json()[
        "is_verified"
    ] is False

    user_id, token = notifier.verifications[
        -1
    ]  # enviado automáticamente al registrarse
    assert str(user_id) == account.id
    response = await client.post(f"{API}/auth/verify", json={"token": token})
    assert response.status_code == 200
    assert "rut" not in response.json()
    assert (await client.get(f"{API}/users/me", headers=account.headers)).json()[
        "is_verified"
    ] is True

    # Reenviar a un usuario ya verificado no genera otro token.
    count = len(notifier.verifications)
    await client.post(f"{API}/auth/request-verify-token", json={"email": account.email})
    assert len(notifier.verifications) == count


async def test_verificacion_con_token_invalido(client: httpx.AsyncClient) -> None:
    response = await client.post(f"{API}/auth/verify", json={"token": "garbage"})
    assert response.status_code == 400
    assert response.json()["detail"] == "VERIFY_USER_BAD_TOKEN"


async def test_solicitar_nuevo_token_de_verificacion(
    client: httpx.AsyncClient, register, notifier
) -> None:
    account = await register()
    count = len(notifier.verifications)
    response = await client.post(
        f"{API}/auth/request-verify-token", json={"email": account.email}
    )
    assert response.status_code == 202
    assert len(notifier.verifications) == count + 1


# ------------------------------------------------------------------ rate limiting
async def test_limita_intentos_de_login(notifier) -> None:
    app = create_app(
        settings_with(AUTH_RATE_LIMIT_ATTEMPTS=3, AUTH_RATE_LIMIT_WINDOW_SECONDS=60)
    )
    app.dependency_overrides[get_notifier] = lambda: notifier
    async with make_client(app) as http:
        codes = [
            (
                await http.post(
                    f"{API}/auth/login",
                    data={"username": "a@example.com", "password": "x"},
                )
            ).status_code
            for _ in range(5)
        ]
        assert codes[:3] == [400, 400, 400]
        assert codes[3:] == [429, 429]
        blocked = await http.post(
            f"{API}/auth/login", data={"username": "a@example.com", "password": "x"}
        )
        assert int(blocked.headers["retry-after"]) >= 1


async def test_limita_intentos_por_cuenta_desde_distintas_ips(notifier) -> None:
    from app.core.rate_limit import RateLimiter

    limiter = RateLimiter(max_attempts=2, window_seconds=60)
    assert limiter.hit("login-user:a@example.com") is None
    assert limiter.hit("login-user:a@example.com") is None
    assert limiter.hit("login-user:a@example.com") is not None
    assert limiter.hit("login-user:b@example.com") is None


async def test_el_limite_no_afecta_a_logout(register, notifier) -> None:
    app = create_app(settings_with(AUTH_RATE_LIMIT_ATTEMPTS=1))
    app.dependency_overrides[get_notifier] = lambda: notifier
    async with make_client(app) as http:
        reg = await http.post(f"{API}/auth/register", json=payload())
        assert reg.status_code == 201
        token = (
            await http.post(
                f"{API}/auth/login",
                data={"username": payload()["email"], "password": PASSWORD},
            )
        ).json()["access_token"]
        for _ in range(3):
            r = await http.post(
                f"{API}/auth/logout", headers={"Authorization": f"Bearer {token}"}
            )
            assert r.status_code == 204


def test_get_settings_es_estable() -> None:
    assert get_settings() is get_settings()
