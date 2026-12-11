from __future__ import annotations

import uuid

import httpx
import pytest

from tests.conftest import API, PASSWORD


# ------------------------------------------------------------------ protección de endpoints
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/users/me"),
        ("PATCH", "/users/me"),
        ("GET", "/users"),
        ("GET", f"/users/{uuid.uuid4()}"),
        ("PATCH", f"/users/{uuid.uuid4()}"),
        ("DELETE", f"/users/{uuid.uuid4()}"),
        ("GET", "/roles"),
        ("POST", "/roles"),
    ],
)
async def test_endpoints_protegidos_exigen_token(
    client: httpx.AsyncClient, method: str, path: str
) -> None:
    response = await client.request(
        method, f"{API}{path}", json={} if method in {"PATCH", "POST"} else None
    )
    assert response.status_code == 401


# ------------------------------------------------------------------ perfil propio
async def test_consultar_perfil_propio(client: httpx.AsyncClient, register) -> None:
    account = await register(phone="+56911112222")
    response = await client.get(f"{API}/users/me", headers=account.headers)
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == account.id
    assert body["email"] == account.email
    assert body["rut"] == account.rut
    assert body["phone"] == "+56911112222"
    assert body["roles"] == []
    assert body["created_at"] and body["updated_at"]
    assert "hashed_password" not in body and "password" not in body


async def test_actualizar_perfil_propio(client: httpx.AsyncClient, register) -> None:
    account = await register()
    before = (await client.get(f"{API}/users/me", headers=account.headers)).json()
    response = await client.patch(
        f"{API}/users/me",
        headers=account.headers,
        json={
            "first_name": "  María ",
            "last_name": "González",
            "phone": "+56 9 8765 4321",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["first_name"], body["last_name"], body["phone"]) == (
        "María",
        "González",
        "+56987654321",
    )
    assert body["updated_at"] >= before["updated_at"]
    assert body["rut"] == account.rut and body["email"] == account.email


async def test_actualizar_contrasena_propia(
    client: httpx.AsyncClient, register
) -> None:
    account = await register()
    new_password = "Another-Passw0rd!"
    assert (
        await client.patch(
            f"{API}/users/me", headers=account.headers, json={"password": new_password}
        )
    ).status_code == 200
    ok = await client.post(
        f"{API}/auth/login", data={"username": account.email, "password": new_password}
    )
    old = await client.post(
        f"{API}/auth/login", data={"username": account.email, "password": PASSWORD}
    )
    assert (ok.status_code, old.status_code) == (200, 400)
    weak = await client.patch(
        f"{API}/users/me", headers=account.headers, json={"password": "weak"}
    )
    assert weak.status_code == 400


@pytest.mark.parametrize(
    "forbidden",
    [
        {"is_superuser": True},
        {"is_active": False},
        {"is_verified": True},
        {"rut": "11.111.111-1"},
        {"id": str(uuid.uuid4())},
        {"hashed_password": "x"},
        {"roles": ["admin"]},
    ],
)
async def test_perfil_no_permite_campos_privilegiados(
    client: httpx.AsyncClient, register, admin, forbidden: dict
) -> None:
    account = await register()
    response = await client.patch(
        f"{API}/users/me", headers=account.headers, json=forbidden
    )
    assert response.status_code == 422

    adm = await admin()
    user = (await client.get(f"{API}/users/{account.id}", headers=adm.headers)).json()
    assert user["is_superuser"] is False
    assert user["is_active"] is True
    assert user["is_verified"] is False
    assert user["rut"] == account.rut


async def test_cambiar_email_reinicia_verificacion_y_reenvia(
    client: httpx.AsyncClient, register, notifier
) -> None:
    account = await register()
    _, token = notifier.verifications[-1]
    await client.post(f"{API}/auth/verify", json={"token": token})
    assert (await client.get(f"{API}/users/me", headers=account.headers)).json()[
        "is_verified"
    ] is True

    count = len(notifier.verifications)
    response = await client.patch(
        f"{API}/users/me", headers=account.headers, json={"email": "New@Example.com"}
    )
    assert response.status_code == 200
    assert response.json()["email"] == "new@example.com"
    assert response.json()["is_verified"] is False
    assert len(notifier.verifications) == count + 1


async def test_cambiar_email_a_uno_existente(
    client: httpx.AsyncClient, register
) -> None:
    first, second = await register(), await register()
    response = await client.patch(
        f"{API}/users/me", headers=second.headers, json={"email": first.email}
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "USER_ALREADY_EXISTS"


async def test_perfil_valida_entradas(client: httpx.AsyncClient, register) -> None:
    account = await register()
    for bad in (
        {"phone": "abc"},
        {"first_name": ""},
        {"email": "no-es-correo"},
        {"first_name": "x" * 101},
    ):
        assert (
            await client.patch(f"{API}/users/me", headers=account.headers, json=bad)
        ).status_code == 422


# ------------------------------------------------------------------ autorización por usuario
async def test_usuario_puede_consultarse_pero_no_a_otros(
    client: httpx.AsyncClient, register
) -> None:
    alice, bob = await register(), await register()
    own = await client.get(f"{API}/users/{alice.id}", headers=alice.headers)
    assert own.status_code == 200 and own.json()["id"] == alice.id
    other = await client.get(f"{API}/users/{bob.id}", headers=alice.headers)
    assert other.status_code == 403


async def test_usuario_sin_permisos_no_puede_administrar(
    client: httpx.AsyncClient, register
) -> None:
    alice, bob = await register(), await register()
    assert (await client.get(f"{API}/users", headers=alice.headers)).status_code == 403
    assert (
        await client.patch(
            f"{API}/users/{bob.id}", headers=alice.headers, json={"is_active": False}
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"{API}/users/{alice.id}",
            headers=alice.headers,
            json={"is_superuser": True},
        )
    ).status_code == 403
    assert (
        await client.delete(f"{API}/users/{bob.id}", headers=alice.headers)
    ).status_code == 403


# ------------------------------------------------------------------ administrador
async def test_admin_consulta_cualquier_usuario(
    client: httpx.AsyncClient, register, admin
) -> None:
    user, adm = await register(), await admin()
    response = await client.get(f"{API}/users/{user.id}", headers=adm.headers)
    assert response.status_code == 200
    assert response.json()["rut"] == user.rut


async def test_admin_usuario_inexistente(client: httpx.AsyncClient, admin) -> None:
    adm = await admin()
    missing = uuid.uuid4()
    for method in ("GET", "PATCH", "DELETE"):
        response = await client.request(
            method,
            f"{API}/users/{missing}",
            headers=adm.headers,
            json={} if method == "PATCH" else None,
        )
        assert response.status_code == 404
    assert (
        await client.get(f"{API}/users/not-a-uuid", headers=adm.headers)
    ).status_code == 422


async def test_admin_listar_con_paginacion_y_filtros(
    client: httpx.AsyncClient, register, admin
) -> None:
    adm = await admin()
    for i in range(3):
        await register(first_name=f"Persona{i}", email=f"lista{i}@example.com")
    everyone = (await client.get(f"{API}/users", headers=adm.headers)).json()
    assert everyone["total"] == 4 and len(everyone["items"]) == 4

    page = (
        await client.get(f"{API}/users?limit=2&offset=2", headers=adm.headers)
    ).json()
    assert (page["total"], len(page["items"]), page["limit"], page["offset"]) == (
        4,
        2,
        2,
        2,
    )

    found = (await client.get(f"{API}/users?q=lista1", headers=adm.headers)).json()
    assert [u["email"] for u in found["items"]] == ["lista1@example.com"]
    wildcard = (await client.get(f"{API}/users?q=%25", headers=adm.headers)).json()
    assert wildcard["total"] == 0  # '%' se escapa; no actúa como comodín

    assert (
        await client.get(f"{API}/users?limit=0", headers=adm.headers)
    ).status_code == 422
    assert (
        await client.get(f"{API}/users?limit=1000", headers=adm.headers)
    ).status_code == 422


async def test_admin_modifica_campos_privilegiados_y_rut(
    client: httpx.AsyncClient, register, admin
) -> None:
    user, adm = await register(), await admin()
    response = await client.patch(
        f"{API}/users/{user.id}",
        headers=adm.headers,
        json={"is_verified": True, "rut": "11.111.111-1", "first_name": "Editado"},
    )
    assert response.status_code == 200
    body = response.json()
    assert (body["is_verified"], body["rut"], body["first_name"]) == (
        True,
        "11111111-1",
        "Editado",
    )


async def test_admin_no_puede_duplicar_rut(
    client: httpx.AsyncClient, register, admin
) -> None:
    first, second, adm = await register(), await register(), await admin()
    response = await client.patch(
        f"{API}/users/{second.id}", headers=adm.headers, json={"rut": first.rut}
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "USER_RUT_ALREADY_EXISTS"


async def test_admin_no_puede_quitarse_su_propio_acceso(
    client: httpx.AsyncClient, admin
) -> None:
    adm = await admin()
    for body in ({"is_active": False}, {"is_superuser": False}):
        response = await client.patch(
            f"{API}/users/{adm.id}", headers=adm.headers, json=body
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "ADMIN_CANNOT_REVOKE_OWN_ACCESS"
    assert (
        await client.delete(f"{API}/users/{adm.id}", headers=adm.headers)
    ).status_code == 400


# ------------------------------------------------------------------ desactivación
async def test_desactivar_usuario_bloquea_login_y_acceso(
    client: httpx.AsyncClient, register, admin
) -> None:
    user, adm = await register(), await admin()
    assert (
        await client.get(f"{API}/users/me", headers=user.headers)
    ).status_code == 200

    assert (
        await client.delete(f"{API}/users/{user.id}", headers=adm.headers)
    ).status_code == 204

    # Nuevas autenticaciones: rechazadas.
    login = await client.post(
        f"{API}/auth/login", data={"username": user.email, "password": PASSWORD}
    )
    assert login.status_code == 400
    assert login.json()["detail"] == "LOGIN_BAD_CREDENTIALS"
    # Token ya emitido: Users Service lo rechaza (consulta el estado del usuario).
    assert (
        await client.get(f"{API}/users/me", headers=user.headers)
    ).status_code == 401
    assert (
        await client.patch(
            f"{API}/users/me", headers=user.headers, json={"first_name": "X"}
        )
    ).status_code == 401

    # Baja lógica: el registro sigue existiendo y es reversible por un administrador.
    stored = (await client.get(f"{API}/users/{user.id}", headers=adm.headers)).json()
    assert stored["is_active"] is False
    assert (
        await client.delete(f"{API}/users/{user.id}", headers=adm.headers)
    ).status_code == 204  # idempotente

    await client.patch(
        f"{API}/users/{user.id}", headers=adm.headers, json={"is_active": True}
    )
    assert (
        await client.post(
            f"{API}/auth/login", data={"username": user.email, "password": PASSWORD}
        )
    ).status_code == 200


async def test_usuario_desactivado_no_puede_recuperar_acceso_por_reset(
    client: httpx.AsyncClient, register, admin, notifier
) -> None:
    user, adm = await register(), await admin()
    await client.delete(f"{API}/users/{user.id}", headers=adm.headers)
    count = len(notifier.resets)
    await client.post(f"{API}/auth/forgot-password", json={"email": user.email})
    assert len(notifier.resets) == count  # sin token para cuentas inactivas
