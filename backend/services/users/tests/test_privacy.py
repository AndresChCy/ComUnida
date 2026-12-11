"""Supresión de datos personales (Ley 21.719): autorización, flujo, plazos y auditoría."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update

from app.core.privacy import ERASURE_FEED_ROLE, PRIVACY_OFFICER_ROLE
from app.db.database import get_sessionmaker
from app.main import create_app
from app.models.erasure import DataErasureRequest
from app.models.role import user_roles
from app.models.user import User
from app.services.notifier import get_notifier
from tests.conftest import API, PASSWORD, make_client, settings_with

PRIV = f"{API}/privacy"
REQS = f"{PRIV}/erasure-requests"
REVIEW = "Revisadas las excepciones del art. 7: no hay obligación legal ni reclamación vigente."


async def self_request(
    client: httpx.AsyncClient, account, **extra: object
) -> httpx.Response:
    return await client.post(
        f"{API}/users/me/erasure-requests",
        headers=account.headers,
        json={"password": account.password, **extra},
    )


async def execute(
    client: httpx.AsyncClient, officer, request_id: str, subject_id: str, **over: object
):
    body = {
        "confirm_user_id": subject_id,
        "password": officer.password,
        "retention_review": REVIEW,
        **over,
    }
    return await client.post(
        f"{REQS}/{request_id}/execute", headers=officer.headers, json=body
    )


async def open_request(client, register, officer):
    """Titular solicita; devuelve (titular, id_solicitud)."""
    subject = await register()
    response = await self_request(client, subject)
    assert response.status_code == 202, response.text
    return subject, response.json()["id"]


# ------------------------------------------------------------------ quién puede qué
OFFICER_ENDPOINTS = [
    ("GET", f"{REQS}"),
    ("POST", f"{REQS}"),
    ("GET", f"{REQS}/{uuid.uuid4()}"),
    ("POST", f"{REQS}/{uuid.uuid4()}/extend"),
    ("POST", f"{REQS}/{uuid.uuid4()}/reject"),
    ("POST", f"{REQS}/{uuid.uuid4()}/execute"),
    ("GET", f"{PRIV}/erasures"),
]


@pytest.mark.parametrize(("method", "url"), OFFICER_ENDPOINTS)
async def test_sin_token_es_401(
    client: httpx.AsyncClient, method: str, url: str
) -> None:
    assert (await client.request(method, url, json={})).status_code == 401


@pytest.mark.parametrize(("method", "url"), OFFICER_ENDPOINTS)
async def test_usuario_normal_y_superusuario_sin_rol_reciben_403(
    client: httpx.AsyncClient, register, admin, method: str, url: str
) -> None:
    normal, superuser = await register(), await admin()
    for account in (normal, superuser):
        response = await client.request(method, url, headers=account.headers, json={})
        assert response.status_code == 403, (method, url, response.text)


async def test_cuenta_de_feed_solo_lee_el_feed(
    client: httpx.AsyncClient, make_account, register
) -> None:
    reader = await make_account((ERASURE_FEED_ROLE,))
    assert (
        await client.get(f"{PRIV}/erasures", headers=reader.headers)
    ).status_code == 200
    assert (await client.get(REQS, headers=reader.headers)).status_code == 403
    subject, request_id = await open_request(client, register, None)
    response = await execute(client, reader, request_id, subject.id)
    assert response.status_code == 403
    assert (
        await client.get(f"{API}/users/me", headers=subject.headers)
    ).status_code == 200


# ------------------------------------------------------------------ el titular solo SOLICITA
async def test_titular_solicita_y_no_se_borra_nada(
    client: httpx.AsyncClient, register, notifier
) -> None:
    subject = await register()
    response = await self_request(client, subject, note="Quiero cerrar mi cuenta")
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "pending"
    due = datetime.fromisoformat(body["due_at"].replace("Z", "+00:00"))
    created = datetime.fromisoformat(body["created_at"].replace("Z", "+00:00"))
    assert (due - created).days == 30
    assert "subject_user_id" not in body and "requested_by_user_id" not in body

    # La cuenta sigue funcionando: solicitar != borrar.
    assert (
        await client.get(f"{API}/users/me", headers=subject.headers)
    ).status_code == 200
    # Acuse de recibo (art. 11).
    assert [n["kind"] for n in notifier.privacy_notices] == ["received"]
    assert notifier.privacy_notices[0]["email"] == subject.email

    mine = (
        await client.get(f"{API}/users/me/erasure-requests", headers=subject.headers)
    ).json()
    assert [r["id"] for r in mine] == [body["id"]]


async def test_titular_debe_reautenticarse_y_no_duplica(
    client: httpx.AsyncClient, register
) -> None:
    subject = await register()
    wrong = await client.post(
        f"{API}/users/me/erasure-requests",
        headers=subject.headers,
        json={"password": "Nope-Nope-123!"},
    )
    assert wrong.status_code == 403
    assert wrong.json()["detail"] == "REAUTHENTICATION_FAILED"
    assert (await self_request(client, subject)).status_code == 202
    again = await self_request(client, subject)
    assert again.status_code == 409
    assert again.json()["detail"] == "ERASURE_REQUEST_ALREADY_OPEN"
    assert (
        await self_request(client, subject, user_id=str(uuid.uuid4()))
    ).status_code == 422


async def test_titular_sin_token_no_puede_solicitar(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/users/me/erasure-requests", json={"password": PASSWORD}
    )
    assert response.status_code == 401


# ------------------------------------------------------------------ registro por el oficial
async def test_oficial_registra_solicitud_con_identidad_verificada(
    client: httpx.AsyncClient, register, make_account, notifier
) -> None:
    officer, subject = await make_account((PRIVACY_OFFICER_ROLE,)), await register()
    ok = await client.post(
        REQS,
        headers=officer.headers,
        json={"user_id": subject.id, "identity_verified": True},
    )
    assert ok.status_code == 201
    body = ok.json()
    assert (body["channel"], body["status"], body["requested_by_user_id"]) == (
        "officer",
        "pending",
        officer.id,
    )
    assert notifier.privacy_notices[-1]["kind"] == "received"

    for bad in (
        {"user_id": subject.id},
        {"user_id": subject.id, "identity_verified": False},
    ):
        assert (
            await client.post(REQS, headers=officer.headers, json=bad)
        ).status_code == 422
    dup = await client.post(
        REQS,
        headers=officer.headers,
        json={"user_id": subject.id, "identity_verified": True},
    )
    assert dup.status_code == 409
    ghost = await client.post(
        REQS,
        headers=officer.headers,
        json={"user_id": str(uuid.uuid4()), "identity_verified": True},
    )
    assert ghost.status_code == 404


async def test_oficial_lista_filtra_y_consulta(
    client: httpx.AsyncClient, register, make_account
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    _, first = await open_request(client, register, officer)
    _, second = await open_request(client, register, officer)
    listing = (await client.get(REQS, headers=officer.headers)).json()
    assert listing["total"] == 2
    assert {i["id"] for i in listing["items"]} == {first, second}
    assert (
        await client.get(f"{REQS}?status=completed", headers=officer.headers)
    ).json()["total"] == 0
    assert (
        await client.get(f"{REQS}?status=bogus", headers=officer.headers)
    ).status_code == 422
    assert (await client.get(f"{REQS}/{first}", headers=officer.headers)).json()[
        "id"
    ] == first
    assert (
        await client.get(f"{REQS}/{uuid.uuid4()}", headers=officer.headers)
    ).status_code == 404


# ------------------------------------------------------------------ ejecución
async def test_ejecutar_elimina_definitivamente_al_titular(
    client: httpx.AsyncClient, register, make_account, admin, notifier
) -> None:
    officer, adm = await make_account((PRIVACY_OFFICER_ROLE,)), await admin()
    subject = await register()
    await client.post(f"{API}/roles", headers=adm.headers, json={"name": "support"})
    role_id = (await client.get(f"{API}/roles", headers=adm.headers)).json()
    support = next(r["id"] for r in role_id if r["name"] == "support")
    await client.post(f"{API}/roles/{support}/users/{subject.id}", headers=adm.headers)
    async with get_sessionmaker()() as session:
        assignments_before = await session.scalar(
            select(func.count())
            .select_from(user_roles)
            .where(user_roles.c.user_id == uuid.UUID(subject.id))
        )
    request_id = (
        await self_request(client, subject, note="mi RUT es 11.111.111-1 y vivo en X")
    ).json()["id"]

    response = await execute(client, officer, request_id, subject.id)
    assert response.status_code == 200
    done = response.json()
    assert done["status"] == "completed"
    assert done["resolved_by_user_id"] == officer.id
    assert done["resolution_note"] == REVIEW
    assert done["request_note"] is None  # el texto libre (posible PII) se borra

    # El usuario dejó de existir.
    assert (
        await client.get(f"{API}/users/{subject.id}", headers=adm.headers)
    ).status_code == 404
    login = await client.post(
        f"{API}/auth/login", data={"username": subject.email, "password": PASSWORD}
    )
    assert login.status_code == 400
    assert (
        await client.get(f"{API}/users/me", headers=subject.headers)
    ).status_code == 401
    async with get_sessionmaker()() as session:
        assert await session.get(User, uuid.UUID(subject.id)) is None
        assignments_after = await session.scalar(
            select(func.count())
            .select_from(user_roles)
            .where(user_roles.c.user_id == uuid.UUID(subject.id))
        )
    assert (
        assignments_before == 1 and assignments_after == 0
    )  # asignaciones de rol eliminadas

    # Aviso al titular a su correo anterior (ya no existe la cuenta).
    assert notifier.privacy_notices[-1]["kind"] == "completed"
    assert notifier.privacy_notices[-1]["email"] == subject.email

    # El libro NO contiene datos personales y sobrevive al borrado.
    ledger = (await client.get(f"{REQS}/{request_id}", headers=officer.headers)).text
    for personal in (
        subject.email,
        subject.rut,
        subject.rut.split("-")[0],
        "11.111.111",
        "vivo en X",
    ):
        assert personal not in ledger

    # Los identificadores quedan libres: el titular puede volver a registrarse (cuenta nueva).
    again = await client.post(
        f"{API}/auth/register",
        json={
            "email": subject.email,
            "password": PASSWORD,
            "rut": subject.rut,
            "first_name": "N",
            "last_name": "N",
        },
    )
    assert again.status_code == 201
    assert again.json()["id"] != subject.id


async def test_ejecutar_exige_confirmacion_reautenticacion_y_revision(
    client: httpx.AsyncClient, register, make_account
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    subject, request_id = await open_request(client, register, officer)

    other = str(uuid.uuid4())
    mismatch = await execute(
        client, officer, request_id, subject.id, confirm_user_id=other
    )
    assert (mismatch.status_code, mismatch.json()["detail"]) == (
        400,
        "ERASURE_CONFIRMATION_MISMATCH",
    )
    bad_pw = await execute(
        client, officer, request_id, subject.id, password="Wrong-Passw0rd!!"
    )
    assert (bad_pw.status_code, bad_pw.json()["detail"]) == (
        403,
        "REAUTHENTICATION_FAILED",
    )
    for missing in ({"retention_review": "corto"}, {"password": ""}):
        assert (
            await execute(client, officer, request_id, subject.id, **missing)
        ).status_code == 422
    # Nada se borró por los intentos fallidos.
    assert (
        await client.get(f"{API}/users/me", headers=subject.headers)
    ).status_code == 200


async def test_una_solicitud_resuelta_no_se_puede_volver_a_resolver(
    client: httpx.AsyncClient, register, make_account
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    subject, request_id = await open_request(client, register, officer)
    assert (await execute(client, officer, request_id, subject.id)).status_code == 200
    again = await execute(client, officer, request_id, subject.id)
    assert (again.status_code, again.json()["detail"]) == (
        409,
        "ERASURE_REQUEST_NOT_PENDING",
    )
    reject = await client.post(
        f"{REQS}/{request_id}/reject",
        headers=officer.headers,
        json={
            "ground": "legal_claims",
            "justification": "Reclamación vigente en tribunales",
        },
    )
    assert reject.status_code == 409


async def test_nadie_decide_sobre_su_propia_solicitud(
    client: httpx.AsyncClient, make_account
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    request_id = (await self_request(client, officer)).json()["id"]
    for call in (
        execute(client, officer, request_id, officer.id),
        client.post(
            f"{REQS}/{request_id}/reject",
            headers=officer.headers,
            json={
                "ground": "legal_claims",
                "justification": "Reclamación vigente en tribunales",
            },
        ),
        client.post(
            f"{REQS}/{request_id}/extend",
            headers=officer.headers,
            json={"reason": "Necesito más tiempo"},
        ),
    ):
        response = await call
        assert (response.status_code, response.json()["detail"]) == (
            403,
            "CANNOT_PROCESS_OWN_REQUEST",
        )
    # Otro oficial sí puede decidir sobre la solicitud del primero.
    colleague = await make_account((PRIVACY_OFFICER_ROLE,))
    assert (await execute(client, colleague, request_id, officer.id)).status_code == 200


async def test_no_se_puede_eliminar_al_ultimo_administrador(
    client: httpx.AsyncClient, make_account
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    only_admin = await make_account(superuser=True)
    request_id = (await self_request(client, only_admin)).json()["id"]
    blocked = await execute(client, officer, request_id, only_admin.id)
    assert (blocked.status_code, blocked.json()["detail"]) == (
        409,
        "CANNOT_ERASE_LAST_ADMIN",
    )

    await make_account(superuser=True)  # ahora hay otro administrador activo
    assert (
        await execute(client, officer, request_id, only_admin.id)
    ).status_code == 200


async def test_modo_dos_personas(
    register, make_account, client: httpx.AsyncClient, notifier
) -> None:
    app = create_app(settings_with(PRIVACY_REQUIRE_FOUR_EYES=True))
    app.dependency_overrides[get_notifier] = lambda: notifier
    first, second = (
        await make_account((PRIVACY_OFFICER_ROLE,)),
        await make_account((PRIVACY_OFFICER_ROLE,)),
    )
    subject = await register()
    async with make_client(app) as http:
        created = await http.post(
            REQS,
            headers=first.headers,
            json={"user_id": subject.id, "identity_verified": True},
        )
        request_id = created.json()["id"]
        own = await execute(http, first, request_id, subject.id)
        assert (own.status_code, own.json()["detail"]) == (403, "FOUR_EYES_REQUIRED")
        assert (await execute(http, second, request_id, subject.id)).status_code == 200


# ------------------------------------------------------------------ rechazo fundado
async def test_rechazo_fundado_informa_derecho_a_reclamar(
    client: httpx.AsyncClient, register, make_account, notifier
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    subject, request_id = await open_request(client, register, officer)
    justification = (
        "Existe una obligación tributaria de conservar los documentos por 6 años."
    )

    response = await client.post(
        f"{REQS}/{request_id}/reject",
        headers=officer.headers,
        json={
            "ground": "legal_or_contractual_obligation",
            "justification": justification,
        },
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert response.json()["rejection_ground"] == "legal_or_contractual_obligation"

    notice = notifier.privacy_notices[-1]
    assert notice["kind"] == "rejected" and notice["email"] == subject.email
    assert justification in notice["detail"]
    assert "30 días hábiles" in notice["detail"] and "Agencia" in notice["detail"]

    # El titular conserva su cuenta, ve la decisión y puede volver a solicitar.
    mine = (
        await client.get(f"{API}/users/me/erasure-requests", headers=subject.headers)
    ).json()
    assert (
        mine[0]["status"] == "rejected" and mine[0]["resolution_note"] == justification
    )
    assert (await self_request(client, subject)).status_code == 202


@pytest.mark.parametrize(
    "body",
    [
        {
            "ground": "inventada",
            "justification": "Una justificación suficientemente larga",
        },
        {"ground": "legal_claims", "justification": "corta"},
        {"ground": "legal_claims"},
    ],
)
async def test_rechazo_exige_causal_valida_y_fundamento(
    client: httpx.AsyncClient, register, make_account, body: dict
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    _, request_id = await open_request(client, register, officer)
    assert (
        await client.post(
            f"{REQS}/{request_id}/reject", headers=officer.headers, json=body
        )
    ).status_code == 422


# ------------------------------------------------------------------ plazos
async def test_prorroga_una_sola_vez(
    client: httpx.AsyncClient, register, make_account, notifier
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    _, request_id = await open_request(client, register, officer)
    before = (await client.get(f"{REQS}/{request_id}", headers=officer.headers)).json()

    ok = await client.post(
        f"{REQS}/{request_id}/extend",
        headers=officer.headers,
        json={"reason": "Complejidad: datos en varios sistemas", "additional_days": 30},
    )
    assert ok.status_code == 200
    body = ok.json()
    created = datetime.fromisoformat(before["created_at"].replace("Z", "+00:00"))
    due = datetime.fromisoformat(body["due_at"].replace("Z", "+00:00"))
    assert body["extended"] is True
    assert (due - created).days == 60
    assert notifier.privacy_notices[-1]["kind"] == "extended"

    second = await client.post(
        f"{REQS}/{request_id}/extend",
        headers=officer.headers,
        json={"reason": "Otra vez más tiempo"},
    )
    assert (second.status_code, second.json()["detail"]) == (
        409,
        "ERASURE_EXTENSION_ALREADY_USED",
    )
    for bad in (
        {"reason": "corta"},
        {"reason": "Motivo válido largo", "additional_days": 31},
    ):
        assert (
            await client.post(
                f"{REQS}/{request_id}/extend", headers=officer.headers, json=bad
            )
        ).status_code == 422


async def test_solicitudes_vencidas_se_pueden_filtrar(
    client: httpx.AsyncClient, register, make_account
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    _, late = await open_request(client, register, officer)
    _, on_time = await open_request(client, register, officer)
    async with get_sessionmaker()() as session:
        await session.execute(
            update(DataErasureRequest)
            .where(DataErasureRequest.id == uuid.UUID(late))
            .values(due_at=datetime.now(UTC) - timedelta(days=1))
        )
        await session.commit()

    overdue = (await client.get(f"{REQS}?overdue=true", headers=officer.headers)).json()
    assert [i["id"] for i in overdue["items"]] == [late]
    assert overdue["items"][0]["overdue"] is True
    assert (await client.get(f"{REQS}/{on_time}", headers=officer.headers)).json()[
        "overdue"
    ] is False


# ------------------------------------------------------------------ feed para otros microservicios
async def test_feed_publica_solo_identificadores_de_usuarios_suprimidos(
    client: httpx.AsyncClient, register, make_account
) -> None:
    officer, reader = (
        await make_account((PRIVACY_OFFICER_ROLE,)),
        await make_account((ERASURE_FEED_ROLE,)),
    )
    erased, kept = await register(), await register()
    erased_request = (await self_request(client, erased)).json()["id"]
    await self_request(client, kept)  # pendiente: no debe aparecer
    await execute(client, officer, erased_request, erased.id)

    feed = (await client.get(f"{PRIV}/erasures", headers=reader.headers)).json()
    assert [(i["request_id"], i["user_id"]) for i in feed] == [
        (erased_request, erased.id)
    ]
    assert set(feed[0]) == {"request_id", "user_id", "completed_at"}

    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert (
        await client.get(
            f"{PRIV}/erasures", params={"since": future}, headers=reader.headers
        )
    ).json() == []
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert (
        len(
            (
                await client.get(
                    f"{PRIV}/erasures", params={"since": past}, headers=reader.headers
                )
            ).json()
        )
        == 1
    )


# ------------------------------------------------------------------ fuerza bruta de la re-autenticación
async def test_reautenticacion_limitada_por_intentos(
    register, notifier, client: httpx.AsyncClient
) -> None:
    subject = await register()
    app = create_app(
        settings_with(AUTH_RATE_LIMIT_ATTEMPTS=3, AUTH_RATE_LIMIT_WINDOW_SECONDS=60)
    )
    app.dependency_overrides[get_notifier] = lambda: notifier
    async with make_client(app) as http:
        codes = [
            (
                await http.post(
                    f"{API}/users/me/erasure-requests",
                    headers=subject.headers,
                    json={"password": "Wrong-Passw0rd!!"},
                )
            ).status_code
            for _ in range(5)
        ]
    assert codes == [403, 403, 403, 429, 429]


# ------------------------------------------------------------------ CLI para el primer oficial
async def test_cli_grant_role_permite_actuar_como_oficial(
    client: httpx.AsyncClient, register
) -> None:
    import argparse

    from app.cli import _grant_role

    account = await register()
    assert (await client.get(REQS, headers=account.headers)).status_code == 403
    args = argparse.Namespace(email=account.email, role=PRIVACY_OFFICER_ROLE)
    assert await _grant_role(args) == 0
    assert (await client.get(REQS, headers=account.headers)).status_code == 200
    assert (
        await _grant_role(argparse.Namespace(email="nadie@example.com", role="x")) == 1
    )


async def test_las_solicitudes_registran_el_estado_en_el_libro(
    client: httpx.AsyncClient, register, make_account
) -> None:
    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    subject, request_id = await open_request(client, register, officer)
    await execute(client, officer, request_id, subject.id)
    async with get_sessionmaker()() as session:
        row = (await session.execute(select(DataErasureRequest))).scalar_one()
    assert row.status == "completed" and row.resolved_at is not None
    assert str(row.subject_user_id) == subject.id
    assert row.identity_verified is True


# ------------------------------------------------------------------ concurrencia (requiere bloqueo de fila: PostgreSQL)
@pytest.mark.skipif(
    not __import__("os").environ["DATABASE_URL"].startswith("postgresql"),
    reason="SELECT ... FOR UPDATE solo existe en PostgreSQL",
)
async def test_decisiones_simultaneas_sobre_la_misma_solicitud_solo_una_prospera(
    client: httpx.AsyncClient, register, make_account
) -> None:
    import asyncio

    officer = await make_account((PRIVACY_OFFICER_ROLE,))
    other = await make_account((PRIVACY_OFFICER_ROLE,))
    subject, request_id = await open_request(client, register, officer)
    reject = client.post(
        f"{REQS}/{request_id}/reject",
        headers=other.headers,
        json={
            "ground": "legal_claims",
            "justification": "Reclamación vigente en tribunales",
        },
    )
    results = await asyncio.gather(
        execute(client, officer, request_id, subject.id),
        execute(client, other, request_id, subject.id),
        reject,
    )
    codes = sorted(r.status_code for r in results)
    assert codes.count(200) == 1 and codes.count(409) == 2, codes
    final = (await client.get(f"{REQS}/{request_id}", headers=officer.headers)).json()[
        "status"
    ]
    still_exists = (
        await client.get(f"{API}/users/me", headers=subject.headers)
    ).status_code == 200
    assert (final == "completed") == (
        not still_exists
    )  # estado coherente: nunca "rechazada" y borrada
