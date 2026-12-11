import os
import time
from decimal import Decimal
from uuid import UUID

# Las pruebas nunca deben tocar la base de datos real ni un SMTP real: se fuerza
# SQLite en memoria y una clave JWT de prueba antes de importar la aplicación
# (que crea su engine y lee la configuración al importarse).
os.environ["DATABASE_URL"] = "sqlite+pysqlite://"
os.environ["JWT_VERIFICATION_KEY"] = "test-only-secret-key-0123456789-abcdefghij"
os.environ["JWT_ALGORITHM"] = "HS256"
os.environ["JWT_ISSUER"] = "users-test"
os.environ["JWT_AUDIENCE"] = "suppliers-test"
os.environ["GRPC_ENABLED"] = "false"

import importlib
import subprocess
import sys
from pathlib import Path

import jwt
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.modules.catalog.models  # noqa: E402,F401
import app.modules.purchase_requests.models  # noqa: E402,F401
import app.modules.suppliers.models  # noqa: E402,F401
from app.composition import build_services  # noqa: E402
from app.modules.notifications.public import (  # noqa: E402
    PurchaseOrderMessage,
    PurchaseOrderNotifier,
)
from app.shared.database import Base  # noqa: E402
from app.shared.security import ALL_PERMISSIONS, Permission  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _ensure_grpc_code() -> None:
    """Genera suppliers_pb2*.py desde el .proto si aún no existen.

    Se ejecuta al importar este conftest, ANTES de que pytest recolecte los
    módulos de prueba (algunos importan el servidor gRPC, que necesita el código
    generado). Si grpcio-tools no está instalado no hace nada: las pruebas gRPC
    fallarán entonces con un mensaje claro de instalación.
    """
    try:
        importlib.import_module("app.proto.suppliers_pb2")
        importlib.import_module("app.proto.suppliers_pb2_grpc")
    except ImportError:
        try:
            import grpc_tools  # noqa: F401
        except ImportError:
            return

        subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_proto.py")], check=True)
        importlib.invalidate_caches()


_ensure_grpc_code()

API = "/api/v1"
JWT_KEY = os.environ["JWT_VERIFICATION_KEY"]
JWT_ISSUER = os.environ["JWT_ISSUER"]
JWT_AUDIENCE = os.environ["JWT_AUDIENCE"]


def make_token(
    *permissions: Permission | str,
    sub: str = "community-shopping",
    expires_in: int = 3600,
    key: str = JWT_KEY,
    algorithm: str = "HS256",
    **claims,
) -> str:
    """Firma un JWT de prueba con los permisos indicados en el claim `scope`."""
    payload = {
        "sub": sub,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "exp": int(time.time()) + expires_in,
        "scope": " ".join(str(p) for p in permissions),
    }
    payload.update(claims)
    payload = {k: v for k, v in payload.items() if v is not None}

    return jwt.encode(payload, key, algorithm=algorithm)


def bearer(*permissions: Permission | str, **kwargs) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(*permissions, **kwargs)}"}


class FakeNotifier(PurchaseOrderNotifier):
    """Notificador en memoria: ni SMTP ni red. Puede simular fallos."""

    def __init__(self) -> None:
        self.sent: list[PurchaseOrderMessage] = []
        self.error: Exception | None = None

    def send_purchase_order(self, message: PurchaseOrderMessage) -> None:
        if self.error is not None:
            raise self.error

        self.sent.append(message)


@pytest.fixture()
def engine():
    url = os.getenv("TEST_DATABASE_URL", "sqlite+pysqlite://")

    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _record):
            dbapi_connection.execute("PRAGMA foreign_keys=ON")
    else:
        # Opcional: TEST_DATABASE_URL=postgresql+psycopg://... (base de pruebas).
        engine = create_engine(url)

    Base.metadata.create_all(engine)

    yield engine

    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False)


@pytest.fixture()
def notifier():
    return FakeNotifier()


@pytest.fixture()
def db(session_factory):
    with session_factory() as session:
        yield session


@pytest.fixture()
def services(db, notifier):
    """Los servicios reales sobre una sesión de prueba (sin REST ni gRPC)."""
    return build_services(db, notifier)


@pytest.fixture()
def scenario(services):
    """Un proveedor con un producto y dos lotes (el ejemplo del enunciado).

    Arroz grado 1 Tucapel: 10 bolsas de 1 kg a $8.000 y 100 bolsas de 1 kg a $72.000.
    """
    supplier = services.suppliers.create_supplier(
        name="Mayorista Sur", email="ventas@mayoristasur.cl", rut="76.123.456-7"
    )
    view = services.catalog.create_product(
        supplier.id,
        name="Arroz grado 1",
        brand="Tucapel",
        category="Granos",
        description="Arroz grado 1",
    )
    small = services.catalog.create_offer(
        view.id, quantity=10, unit_of_measure="bolsa",
        unit_content="1", content_unit="kg", total_price="8000",
    )
    large = services.catalog.create_offer(
        view.id, quantity=100, unit_of_measure="bolsa",
        unit_content="1", content_unit="kg", total_price="72000",
    )

    class Scenario:
        pass

    s = Scenario()
    s.supplier, s.product, s.small, s.large = supplier, view, small, large

    return s


# ------------------------------------------------------------- REST (lazy)

@pytest.fixture()
def client(session_factory, notifier):
    """Cliente HTTP con base de datos en memoria y notificador simulado."""
    from fastapi.testclient import TestClient

    from app.dependencies import notifier_dependency
    from app.main import app
    from app.shared.database import get_db

    def override_db():
        session = session_factory()

        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[notifier_dependency] = lambda: notifier

    yield TestClient(app)

    app.dependency_overrides.clear()


@pytest.fixture()
def admin():
    """Cabeceras con todos los permisos (rol de administración)."""
    return bearer(*ALL_PERMISSIONS)


def money(value) -> Decimal:
    return Decimal(str(value))


def as_uuid(value) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


# ------------------------------------------------------------- gRPC (lazy)

@pytest.fixture(scope="session")
def pb():
    """Módulo generado desde el .proto (`python scripts/generate_proto.py`)."""
    try:
        return importlib.import_module("app.proto.suppliers_pb2")
    except ImportError:
        pytest.fail(
            "Falta el código gRPC generado y grpcio-tools no está instalado. "
            "Ejecuta: pip install -r requirements-dev.txt && python scripts/generate_proto.py"
        )


class Aborted(Exception):
    """Lo que lanza FakeContext.abort (en gRPC real sería grpc.aio.AbortError)."""

    def __init__(self, code, details):
        super().__init__(details)
        self.code, self.details = code, details


class FakeContext:
    async def abort(self, code, details):
        raise Aborted(code, details)


@pytest.fixture()
def provider(session_factory, notifier):
    from app.grpc_server.runtime import ServiceProvider

    return ServiceProvider(session_factory, lambda: notifier)


@pytest.fixture()
def servicers(pb, provider):
    """Los tres servicers gRPC sobre la misma base de datos y notificador de prueba."""
    from types import SimpleNamespace

    from app.grpc_server.servicers.catalog_servicer import CatalogServicer
    from app.grpc_server.servicers.purchase_servicer import PurchaseServicer
    from app.grpc_server.servicers.supplier_servicer import SupplierServicer

    return SimpleNamespace(
        suppliers=SupplierServicer(provider),
        catalog=CatalogServicer(provider),
        purchases=PurchaseServicer(provider),
    )
