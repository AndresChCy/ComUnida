import os
from uuid import UUID, uuid4, uuid5, NAMESPACE_OID

# Las pruebas nunca deben tocar una base real: SQLite en memoria, forzada antes
# de importar la aplicación (que crea su engine al importarse).
os.environ["DATABASE_URL"] = "sqlite+pysqlite://"
os.environ["INTERNAL_API_TOKEN"] = "test-internal-token"
os.environ["PUBLIC_API_URL"] = "http://localhost:8001"
os.environ["FRONTEND_URL"] = "http://localhost:5173"

import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: E402,F401
from app.dependencies import get_orders_client, get_transbank_client  # noqa: E402
from app.shared.auth import get_token_validator  # noqa: E402
from app.shared.security import JWTValidator  # noqa: E402
from app.main import app  # noqa: E402
from app.orders_client import PaymentIntent  # noqa: E402
from app.shared.database import Base, get_db  # noqa: E402
from app.shared.exceptions import OrdersServiceUnavailableError  # noqa: E402
from app.transbank import (  # noqa: E402
    TransbankError,
    TransbankResult,
    TransbankTransaction,
)

API = "/api/v1"
FRONTEND = "http://localhost:5173"
ISS, AUD = "users-service", "payments-service"

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PRIVATE = _KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode()
PUBLIC = _KEY.public_key().public_bytes(
    serialization.Encoding.PEM,
    serialization.PublicFormat.SubjectPublicKeyInfo,
).decode()


def make_token(user_id, *, key=PRIVATE, alg="RS256", **overrides) -> str:
    """JWT RS256 como los emite Users, con la audiencia de este servicio."""
    now = int(time.time())
    claims = {
        "iss": ISS, "sub": str(user_id), "aud": ["users-service", AUD, "api-gateway"],
        "iat": now, "exp": now + 1800, "jti": uuid4().hex,
    }
    claims.update(overrides)

    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key, algorithm=alg)


def bearer(user_id, **kw) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(user_id, **kw)}"}


class FakeOrdersClient:
    """Sustituto en memoria de community_shopping: registra cada llamada."""

    def __init__(self) -> None:
        self.amount = 16_500
        self.prepare_error: Exception | None = None
        self.settle_down = False
        self.prepared: list[tuple[UUID, UUID]] = []
        self.settled: list[dict] = []

    def prepare_payment(self, order_id, user_id) -> PaymentIntent:
        self.prepared.append((order_id, user_id))

        if self.prepare_error is not None:
            raise self.prepare_error

        return PaymentIntent(
            participant_id=uuid5(NAMESPACE_OID, f"{order_id}:{user_id}"),  # una participación por persona y pedido
            order_id=order_id,
            user_id=user_id,
            amount=self.amount,
        )

    def settle_payment(self, order_id, user_id, amount, approved) -> None:
        if self.settle_down:
            raise OrdersServiceUnavailableError("Could not reach the orders service")

        self.settled.append(
            {"order_id": order_id, "user_id": user_id, "amount": amount, "approved": approved}
        )


class FakeTransbank:
    def __init__(self) -> None:
        self.created: list[dict] = []
        self.committed: list[str] = []
        self.approve = True
        self.down = False

    def create(self, buy_order, session_id, amount, return_url):
        if self.down:
            raise TransbankError("Could not reach Transbank")

        token = f"tok-{len(self.created) + 1}"
        self.created.append({
            "token": token,
            "buy_order": buy_order,
            "session_id": session_id,
            "amount": amount,
            "return_url": return_url,
        })

        return TransbankTransaction(token=token, url="https://webpay.test/init")

    def commit(self, token):
        self.committed.append(token)
        amount = next(c["amount"] for c in self.created if c["token"] == token)

        if self.approve:
            return TransbankResult("AUTHORIZED", 0, amount, "1213", {"status": "AUTHORIZED"})

        return TransbankResult("FAILED", -1, amount, None, {"status": "FAILED"})


@pytest.fixture()
def engine():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    yield engine

    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False)


@pytest.fixture()
def orders():
    return FakeOrdersClient()


@pytest.fixture()
def tbk():
    return FakeTransbank()


@pytest.fixture()
def client(session_factory, orders, tbk):
    def override_get_db():
        db = session_factory()

        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_orders_client] = lambda: orders
    app.dependency_overrides[get_transbank_client] = lambda: tbk
    app.dependency_overrides[get_token_validator] = lambda: JWTValidator(PUBLIC, issuer=ISS, audience=AUD)

    yield TestClient(app)

    app.dependency_overrides.clear()
