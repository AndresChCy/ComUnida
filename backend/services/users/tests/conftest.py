"""Fixtures de prueba.

La configuración se fija ANTES de importar la aplicación. Las pruebas usan SQLite
(aiosqlite) para ser rápidas y no requerir infraestructura; el tipo UUID de FastAPI Users
(GUID) y los modelos son portables. La validación contra PostgreSQL real está descrita en
el README (``DATABASE_URL`` apuntando a Postgres también funciona con esta misma suite).
"""

from __future__ import annotations

import os
import tempfile
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from app.core.keys import generate_rsa_keypair

_TMP = Path(tempfile.mkdtemp(prefix="users-service-tests-"))
PRIVATE_PEM, PUBLIC_PEM = generate_rsa_keypair(2048)
OTHER_PRIVATE_PEM, OTHER_PUBLIC_PEM = generate_rsa_keypair(2048)

os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DATABASE_URL": os.environ.get(
            "TEST_DATABASE_URL", f"sqlite+aiosqlite:///{_TMP}/test.db"
        ),
        "JWT_PRIVATE_KEY": PRIVATE_PEM,
        "JWT_ISSUER": "users-service",
        "JWT_SERVICE_AUDIENCE": "users-service",
        "JWT_AUDIENCES": "users-service,community-service,orders-service",
        "JWT_KEY_ID": "test-key-1",
        "RESET_PASSWORD_TOKEN_SECRET": "test-reset-secret-test-reset-secret-123",
        "VERIFICATION_TOKEN_SECRET": "test-verify-secret-test-verify-secret-123",
        "AUTH_RATE_LIMIT_ATTEMPTS": "0",
        "LOG_LEVEL": "WARNING",
    }
)

import httpx  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase  # noqa: E402

from app.auth.manager import UserManager  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.rut import compute_check_digit  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.database import get_engine, get_sessionmaker  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.schemas.user import UserCreate  # noqa: E402
from app.services.notifier import LoggingNotifier, get_notifier  # noqa: E402

PASSWORD = "Correct-Horse-9!"
API = "/api/v1"


def rut_for(number: int) -> str:
    """RUT válido y normalizado a partir de un número de 7-8 dígitos."""
    body = str(number)
    return f"{body}-{compute_check_digit(body)}"


@dataclass
class InMemoryNotifier:
    verifications: list[tuple[uuid.UUID, str]] = field(default_factory=list)
    resets: list[tuple[uuid.UUID, str]] = field(default_factory=list)
    privacy_notices: list[dict] = field(default_factory=list)

    async def send_verification(self, user: User, token: str) -> None:
        self.verifications.append((user.id, token))

    async def send_password_reset(self, user: User, token: str) -> None:
        self.resets.append((user.id, token))

    async def send_privacy_notice(
        self, email, kind, request_id, due_at, detail
    ) -> None:
        self.privacy_notices.append(
            {
                "email": email,
                "kind": kind,
                "request_id": request_id,
                "due_at": due_at,
                "detail": detail,
            }
        )


@pytest.fixture(autouse=True)
async def database() -> AsyncIterator[None]:
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(
            Base.metadata.create_all
        )  # solo en pruebas; producción usa Alembic
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()


@pytest.fixture
def notifier() -> InMemoryNotifier:
    return InMemoryNotifier()


@pytest.fixture
def app(notifier: InMemoryNotifier) -> FastAPI:
    application = create_app()
    application.dependency_overrides[get_notifier] = lambda: notifier
    return application


def make_client(application: FastAPI) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=application)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with make_client(app) as http:
        yield http


# --------------------------------------------------------------------------- fábricas
_counter = iter(range(10_000_001, 90_000_000))


@dataclass
class Account:
    id: str
    email: str
    rut: str
    password: str
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


async def _login(client: httpx.AsyncClient, email: str, password: str) -> str:
    response = await client.post(
        f"{API}/auth/login", data={"username": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


RegisterFactory = Callable[..., Awaitable[Account]]


@pytest.fixture
def register(client: httpx.AsyncClient) -> RegisterFactory:
    """Registra un usuario por la API pública y hace login."""

    async def factory(**overrides: object) -> Account:
        n = next(_counter)
        payload = {
            "email": f"user{n}@example.com",
            "password": PASSWORD,
            "rut": rut_for(n),
            "first_name": "Ana",
            "last_name": "Pérez",
            **overrides,
        }
        response = await client.post(f"{API}/auth/register", json=payload)
        assert response.status_code == 201, response.text
        email = str(payload["email"]).lower()
        token = await _login(client, email, str(payload["password"]))
        return Account(
            response.json()["id"], email, rut_for(n), str(payload["password"]), token
        )

    return factory


@pytest.fixture
def admin(client: httpx.AsyncClient) -> Callable[..., Awaitable[Account]]:
    """Crea un superusuario directamente en BD (como lo haría el CLI) y hace login."""

    async def factory() -> Account:
        n = next(_counter)
        email = f"admin{n}@example.com"
        async with get_sessionmaker()() as session:
            manager = UserManager(
                SQLAlchemyUserDatabase(session, User), LoggingNotifier(), get_settings()
            )
            user = await manager.create(
                UserCreate(
                    email=email,
                    password=PASSWORD,
                    rut=rut_for(n),
                    first_name="Root",
                    last_name="Admin",
                    is_superuser=True,
                    is_verified=True,
                ),
                safe=False,
            )
        token = await _login(client, email, PASSWORD)
        return Account(str(user.id), email, rut_for(n), PASSWORD, token)

    return factory


def settings_with(**updates: object) -> Settings:
    return get_settings().model_copy(update=updates)


@pytest.fixture
def make_account(client: httpx.AsyncClient) -> Callable[..., Awaitable[Account]]:
    """Cuenta creada en BD con roles globales (creándolos si no existen) y login."""

    async def factory(
        roles: tuple[str, ...] = (), *, superuser: bool = False
    ) -> Account:
        from sqlalchemy import select

        from app.models.role import Role

        n = next(_counter)
        email = f"acct{n}@example.com"
        async with get_sessionmaker()() as session:
            manager = UserManager(
                SQLAlchemyUserDatabase(session, User), LoggingNotifier(), get_settings()
            )
            user = await manager.create(
                UserCreate(
                    email=email,
                    password=PASSWORD,
                    rut=rut_for(n),
                    first_name="Rol",
                    last_name="Holder",
                    is_superuser=superuser,
                    is_verified=True,
                ),
                safe=False,
            )
            for name in roles:
                role = (
                    await session.execute(select(Role).where(Role.name == name))
                ).scalar_one_or_none() or Role(name=name)
                user.roles.append(role)
            await session.commit()
        token = await _login(client, email, PASSWORD)
        return Account(str(user.id), email, rut_for(n), PASSWORD, token)

    return factory


@pytest.fixture
def make_service_client() -> Callable[..., Awaitable[tuple[str, str]]]:
    """Crea un service client en BD y devuelve ``(client_id, client_secret)``."""

    async def factory(
        scopes: tuple[str, ...] = ("users:read-status",), name: str | None = None
    ):
        from app.services import service_client_service

        async with get_sessionmaker()() as session:
            client, secret = await service_client_service.create_client(
                session, name or f"svc-{next(_counter)}", list(scopes)
            )
        return client.name, secret

    return factory


@pytest.fixture
def service_headers(client: httpx.AsyncClient, make_service_client):
    """Obtiene un token de servicio y devuelve sus cabeceras Authorization."""

    async def factory(
        scopes: tuple[str, ...] = ("users:read-status",),
    ) -> dict[str, str]:
        name, secret = await make_service_client(scopes)
        response = await client.post(
            f"{API}/auth/service-token",
            data={
                "grant_type": "client_credentials",
                "client_id": name,
                "client_secret": secret,
            },
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return factory
