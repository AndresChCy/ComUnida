import time
import uuid

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

SUPPLIERS_KEY = "k" * 48
USER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


@pytest.fixture(scope="session")
def keypair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return (
        private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode(),
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode(),
    )


@pytest.fixture()
def make_token(keypair):
    def _make(user_id=USER_ID, *, audience=("users-service", "community-service", "payments-service", "api-gateway"),
              issuer="users-service", ttl=600, key=None, algorithm="RS256"):
        now = int(time.time())
        claims = {"iss": issuer, "sub": str(user_id), "aud": list(audience),
                  "iat": now, "exp": now + ttl, "jti": uuid.uuid4().hex}
        return jwt.encode(claims, key or keypair[0], algorithm=algorithm, headers={"kid": "k1"})

    return _make


class Upstreams:
    """Simula Users, Community, Suppliers y Payments y registra lo que el gateway les envía."""

    def __init__(self):
        self.calls: list[httpx2.Request] = []
        self.handlers: dict[str, object] = {}      # host -> función(request) -> Response
        self.fail: dict[str, Exception] = {}

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.calls.append(request)
        host = request.url.host

        if host in self.fail:
            raise self.fail[host]

        return self.handlers[host](request)

    def to(self, host: str) -> list[httpx2.Request]:
        return [c for c in self.calls if c.url.host == host]


@pytest.fixture()
def upstreams():
    up = Upstreams()
    up.handlers["users"] = lambda r: httpx2.Response(200, json={"ok": "users"})
    up.handlers["community"] = lambda r: httpx2.Response(200, json={"ok": "community"})
    up.handlers["suppliers"] = lambda r: httpx2.Response(200, json={"ok": "suppliers"})
    up.handlers["payments"] = lambda r: httpx2.Response(200, json={"ok": "payments"})
    return up


@pytest.fixture()
def settings(keypair):
    return Settings(
        users_url="http://users", community_url="http://community", suppliers_url="http://suppliers",
        payments_url="http://payments",
        jwt_public_key=keypair[1], suppliers_jwt_key=SUPPLIERS_KEY, admin_cache_ttl_seconds=30,
        max_body_bytes=1000,
    )


@pytest.fixture()
def make_client(upstreams):
    clients = []

    def _make(settings):
        client = TestClient(create_app(settings, transport=httpx2.MockTransport(upstreams)))
        client.__enter__()
        clients.append(client)
        return client

    yield _make

    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture()
def client(make_client, settings):
    return make_client(settings)


@pytest.fixture()
def auth(make_token):
    return {"Authorization": f"Bearer {make_token()}"}
