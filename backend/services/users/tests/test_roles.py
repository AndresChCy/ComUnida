from __future__ import annotations

import uuid

import httpx
import pytest

from tests.conftest import API


async def create_role(
    client: httpx.AsyncClient, headers: dict, name: str = "support", **extra: object
):
    return await client.post(
        f"{API}/roles", headers=headers, json={"name": name, **extra}
    )


async def test_crear_y_listar_roles(client: httpx.AsyncClient, admin) -> None:
    adm = await admin()
    created = await create_role(client, adm.headers, "Support", description="Soporte")
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "support"  # normalizado a minúsculas
    assert body["description"] == "Soporte"

    await create_role(client, adm.headers, "moderator")
    listed = (await client.get(f"{API}/roles", headers=adm.headers)).json()
    assert [r["name"] for r in listed] == ["moderator", "support"]


async def test_rol_duplicado_devuelve_409(client: httpx.AsyncClient, admin) -> None:
    adm = await admin()
    assert (await create_role(client, adm.headers, "support")).status_code == 201
    response = await create_role(client, adm.headers, "SUPPORT")
    assert response.status_code == 409
    assert response.json()["detail"] == "ROLE_ALREADY_EXISTS"


@pytest.mark.parametrize("name", ["", "a", "1abc", "con espacios", "x" * 51, "ñandú"])
async def test_nombre_de_rol_invalido(
    client: httpx.AsyncClient, admin, name: str
) -> None:
    adm = await admin()
    assert (await create_role(client, adm.headers, name)).status_code == 422


async def test_modificar_rol(client: httpx.AsyncClient, admin) -> None:
    adm = await admin()
    role = (await create_role(client, adm.headers, "support")).json()
    other = (await create_role(client, adm.headers, "moderator")).json()

    updated = await client.patch(
        f"{API}/roles/{role['id']}",
        headers=adm.headers,
        json={"name": "helpdesk", "description": "Mesa de ayuda"},
    )
    assert updated.status_code == 200
    assert (updated.json()["name"], updated.json()["description"]) == (
        "helpdesk",
        "Mesa de ayuda",
    )

    clash = await client.patch(
        f"{API}/roles/{role['id']}", headers=adm.headers, json={"name": other["name"]}
    )
    assert clash.status_code == 409
    same = await client.patch(
        f"{API}/roles/{role['id']}", headers=adm.headers, json={"name": "helpdesk"}
    )
    assert same.status_code == 200
    missing = await client.patch(
        f"{API}/roles/{uuid.uuid4()}", headers=adm.headers, json={"description": "x"}
    )
    assert missing.status_code == 404


async def test_asignar_y_retirar_rol(
    client: httpx.AsyncClient, register, admin
) -> None:
    user, adm = await register(), await admin()
    role = (await create_role(client, adm.headers, "support")).json()

    assert (
        await client.post(
            f"{API}/roles/{role['id']}/users/{user.id}", headers=adm.headers
        )
    ).status_code == 204
    # idempotente
    assert (
        await client.post(
            f"{API}/roles/{role['id']}/users/{user.id}", headers=adm.headers
        )
    ).status_code == 204

    me = (await client.get(f"{API}/users/me", headers=user.headers)).json()
    assert [r["name"] for r in me["roles"]] == ["support"]
    as_admin = (await client.get(f"{API}/users/{user.id}", headers=adm.headers)).json()
    assert [r["name"] for r in as_admin["roles"]] == ["support"]

    assert (
        await client.delete(
            f"{API}/roles/{role['id']}/users/{user.id}", headers=adm.headers
        )
    ).status_code == 204
    assert (
        await client.delete(
            f"{API}/roles/{role['id']}/users/{user.id}", headers=adm.headers
        )
    ).status_code == 204
    assert (await client.get(f"{API}/users/me", headers=user.headers)).json()[
        "roles"
    ] == []


async def test_asignar_rol_o_usuario_inexistente(
    client: httpx.AsyncClient, register, admin
) -> None:
    user, adm = await register(), await admin()
    role = (await create_role(client, adm.headers, "support")).json()
    for url in (
        f"{API}/roles/{uuid.uuid4()}/users/{user.id}",
        f"{API}/roles/{role['id']}/users/{uuid.uuid4()}",
    ):
        assert (await client.post(url, headers=adm.headers)).status_code == 404
        assert (await client.delete(url, headers=adm.headers)).status_code == 404


async def test_usuario_normal_no_administra_roles(
    client: httpx.AsyncClient, register, admin
) -> None:
    user, adm = await register(), await admin()
    role = (await create_role(client, adm.headers, "support")).json()
    assert (await client.get(f"{API}/roles", headers=user.headers)).status_code == 403
    assert (await create_role(client, user.headers, "other")).status_code == 403
    assert (
        await client.patch(
            f"{API}/roles/{role['id']}", headers=user.headers, json={"name": "x1"}
        )
    ).status_code == 403
    # Ni siquiera auto-asignándose un rol.
    assert (
        await client.post(
            f"{API}/roles/{role['id']}/users/{user.id}", headers=user.headers
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"{API}/roles/{role['id']}/users/{user.id}", headers=user.headers
        )
    ).status_code == 403


async def test_require_roles_permite_rol_o_admin(
    client: httpx.AsyncClient, register, admin, app
) -> None:
    """La dependencia reutilizable ``require_roles`` (para endpoints futuros)."""
    from fastapi import Depends

    from app.dependencies.permissions import require_roles
    from app.models.user import User

    @app.get("/_probe")
    async def probe(user: User = Depends(require_roles("support"))) -> dict[str, str]:
        return {"ok": str(user.id)}

    user, adm = await register(), await admin()
    assert (await client.get("/_probe", headers=user.headers)).status_code == 403
    role = (await create_role(client, adm.headers, "support")).json()
    await client.post(f"{API}/roles/{role['id']}/users/{user.id}", headers=adm.headers)
    assert (await client.get("/_probe", headers=user.headers)).status_code == 200
    assert (await client.get("/_probe", headers=adm.headers)).status_code == 200


async def test_eliminar_usuario_en_bd_borra_sus_asignaciones(
    client: httpx.AsyncClient, register, admin
) -> None:
    """ON DELETE CASCADE en user_roles (se comprueba a nivel de modelo/metadata)."""
    from app.models.role import user_roles

    for fk in user_roles.foreign_keys:
        assert fk.ondelete == "CASCADE"
