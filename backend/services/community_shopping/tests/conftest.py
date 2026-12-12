import importlib
import os
import subprocess
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

# Las pruebas nunca deben tocar la base de datos real: se fuerza SQLite en
# memoria antes de importar la aplicación (que crea su engine al importarse).
os.environ["DATABASE_URL"] = "sqlite+pysqlite://"
# Hermético frente al .env local: la verificación de productos va activa y nunca
# se llama a un Suppliers real (los tests lo sustituyen por un mock en memoria).
os.environ["SUPPLIERS_VALIDATE_PRODUCTS"] = "true"

ROOT = Path(__file__).resolve().parents[1]


def _ensure_grpc_code() -> None:
    """Genera suppliers_pb2*.py desde el .proto si aún no existen.

    Se ejecuta al importar este conftest, ANTES de que pytest recolecte los módulos
    de prueba (algunos importan el código generado). Si grpcio-tools no está
    instalado no hace nada: los tests que lo necesitan fallarán con un error claro.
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

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.modules.communities.models  # noqa: E402,F401
import app.modules.orders.models  # noqa: E402,F401
import app.shared.privacy_log  # noqa: E402,F401
from app.shared.auth import get_token_validator  # noqa: E402
from app.dependencies import (  # noqa: E402
    get_communities_public,
    get_suppliers_client,
    get_users_client,
)
from app.main import app  # noqa: E402
from app.modules.communities.models.community import Community  # noqa: E402
from app.modules.communities.public import (  # noqa: E402
    CommunitiesPublic,
    CommunityRole,
)
from app.modules.communities.repositories import community_repository  # noqa: E402
from app.shared.database import Base, get_db  # noqa: E402
from app.shared.exceptions import ConflictError, NotFoundError  # noqa: E402
from app.shared.suppliers_client import (  # noqa: E402
    CatalogOffer,
    CatalogProduct,
    CatalogSupplier,
    PurchaseItemInfo,
    PurchaseRequestInfo,
)

API = "/api/v1"


def future_closing(days: float = 3) -> str:
    """Fecha límite válida para crear un pedido (con zona horaria, futura y dentro de 7 días)."""
    from datetime import timedelta

    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


class FakeUsersClient:
    """Mock en memoria del microservicio Users (que no se implementa aquí)."""

    def __init__(self) -> None:
        self.users: dict[UUID, bool] = {}   # id -> is_active
        self.calls: list[tuple] = []

    def add_user(self, active: bool = True) -> UUID:
        user_id = uuid4()
        self.users[user_id] = active

        return user_id

    def is_active_user(self, user_id) -> bool:
        self.calls.append(("is_active_user", user_id))
        return self.users.get(user_id, False)


class FakeSuppliersClient:
    """Mock en memoria del microservicio Suppliers (su servidor gRPC no se levanta aquí).

    Imita lo observable del servicio real: solo es visible lo comprable (producto
    activo), el precio y el total los calcula el "servidor" con los lotes
    almacenados, y enviar es idempotente.
    """

    def __init__(self) -> None:
        self.products: dict[UUID, CatalogProduct] = {}
        self.inactive: set[UUID] = set()
        self.requests: dict[UUID, PurchaseRequestInfo] = {}
        self.calls: list[tuple] = []
        # Si se define, la operación correspondiente lanza este error (p. ej.
        # ExternalServiceError para simular Suppliers caído).
        self.error: Exception | None = None
        self.send_error: Exception | None = None

    # ---- preparación de datos de prueba
    def add_product(
        self,
        name: str = "Arroz grado 1",
        *,
        supplier_id: UUID | None = None,
        supplier_name: str = "Mayorista Sur",
        category: str | None = "Granos",
        brand: str | None = "Tucapel",
        offers: tuple[tuple[int, str, str, str, str], ...] = ((10, "bolsa", "1", "kg", "8000"),),
    ) -> CatalogProduct:
        """`offers` = (unidades del lote, unidad, contenido, unidad de contenido, precio del lote)."""
        product_id = uuid4()
        product = CatalogProduct(
            id=product_id,
            supplier=CatalogSupplier(id=supplier_id or uuid4(), name=supplier_name),
            name=name,
            description=None,
            category=category,
            brand=brand,
            offers=[
                CatalogOffer(
                    id=uuid4(),
                    quantity=quantity,
                    unit_of_measure=unit,
                    unit_content=Decimal(content),
                    content_unit=content_unit,
                    total_price=Decimal(price),
                    currency="CLP",
                )
                for quantity, unit, content, content_unit, price in offers
            ],
        )
        self.products[product_id] = product

        return product

    def deactivate(self, product_id: UUID) -> None:
        self.inactive.add(product_id)

    def set_status(self, request_id: UUID, status: str) -> None:
        """Simula que Suppliers cambió el estado (p. ej. CANCELLED o CONFIRMED)."""
        request = self.requests[request_id]
        self.requests[request_id] = PurchaseRequestInfo(**{**request.__dict__, "status": status})

    # ---- contrato SuppliersClient
    def _fail(self) -> None:
        if self.error is not None:
            raise self.error

    def get_product(self, product_id):
        self.calls.append(("get_product", product_id))
        self._fail()

        if product_id in self.inactive:
            return None

        return self.products.get(product_id)

    def list_catalog(self, *, supplier_id=None, category=None, name=None, limit=100, offset=0):
        self.calls.append(("list_catalog", supplier_id, category, name))
        self._fail()
        found = [
            p for p in self.products.values()
            if p.id not in self.inactive
            and (supplier_id is None or p.supplier.id == supplier_id)
            and (category is None or (p.category or "").lower() == category.lower())
            and (name is None or name.lower() in p.name.lower())
        ]

        return sorted(found, key=lambda p: p.name)[offset:offset + limit]

    def create_purchase_request(self, *, supplier_id, source_order_id, delivery_address, contact_email, items):
        self.calls.append(("create_purchase_request", supplier_id, source_order_id))
        self._fail()
        by_offer = {
            offer.id: (product, offer)
            for product in self.products.values()
            for offer in product.offers
        }
        lines = []

        for offer_id, lots in items:
            if offer_id not in by_offer:
                raise NotFoundError(f"Lot offer not found: {offer_id}")

            product, offer = by_offer[offer_id]

            if product.supplier.id != supplier_id:
                raise ConflictError("Offer does not belong to the supplier")

            lines.append(
                PurchaseItemInfo(
                    lot_offer_id=offer.id,
                    product_name=product.name,
                    lot_quantity=offer.quantity,
                    unit_of_measure=offer.unit_of_measure,
                    unit_content=offer.unit_content,
                    content_unit=offer.content_unit,
                    number_of_lots=lots,
                    unit_price=offer.total_price,
                    subtotal=offer.total_price * lots,
                )
            )

        now = datetime.now(timezone.utc)
        request = PurchaseRequestInfo(
            id=uuid4(),
            supplier_id=supplier_id,
            source_order_id=source_order_id,
            delivery_address=delivery_address,
            contact_email=contact_email,
            status="DRAFT",
            total_price=sum((line.subtotal for line in lines), Decimal("0")),
            currency="CLP",
            items=lines,
            sent_at=None,
            last_error=None,
            created_at=now,
            updated_at=now,
        )
        self.requests[request.id] = request

        return request

    def list_purchase_requests(self, *, source_order_id):
        self.calls.append(("list_purchase_requests", source_order_id))
        self._fail()

        return [r for r in self.requests.values() if r.source_order_id == source_order_id]

    def get_purchase_request(self, request_id):
        self.calls.append(("get_purchase_request", request_id))
        self._fail()

        if request_id not in self.requests:
            raise NotFoundError("Purchase request not found")

        return self.requests[request_id]

    def send_purchase_request(self, request_id):
        self.calls.append(("send_purchase_request", request_id))
        self._fail()
        request = self.get_purchase_request(request_id)

        if request.status == "SENT":
            return request                              # idempotente

        if self.send_error is not None:
            raise self.send_error

        self.set_status(request_id, "SENT")
        self.requests[request_id] = PurchaseRequestInfo(
            **{**self.requests[request_id].__dict__, "sent_at": datetime.now(timezone.utc)}
        )

        return self.requests[request_id]


class FakeCommunitiesPublic(CommunitiesPublic):
    """Sustituto en memoria de la interfaz pública de Communities.

    Permite probar Orders sin la funcionalidad de membresías (aún pendiente) y
    registra cada llamada para comprobar que Orders usa la interfaz pública.
    """

    def __init__(self) -> None:  # no llama a super(): no necesita sesión
        self.communities: set[UUID] = set()
        self.memberships: dict[tuple[UUID, UUID], CommunityRole] = {}
        self.calls: list[tuple] = []

    def add_community(self, community_id: UUID) -> None:
        self.communities.add(community_id)

    def add_member(self, user_id, community_id, role=CommunityRole.MEMBER) -> None:
        self.memberships[(user_id, community_id)] = role

    def community_exists(self, community_id) -> bool:
        self.calls.append(("community_exists", community_id))
        return community_id in self.communities

    def is_member(self, user_id, community_id) -> bool:
        self.calls.append(("is_member", user_id, community_id))
        return (user_id, community_id) in self.memberships

    def has_role(self, user_id, community_id, role) -> bool:
        self.calls.append(("has_role", user_id, community_id, role))
        return self.memberships.get((user_id, community_id)) == role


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


def _override_db(session_factory):
    def override_get_db():
        db = session_factory()

        try:
            yield db
        finally:
            db.close()

    return override_get_db


@pytest.fixture()
def fake_users():
    return FakeUsersClient()


@pytest.fixture()
def fake_communities():
    return FakeCommunitiesPublic()


@pytest.fixture()
def fake_suppliers():
    return FakeSuppliersClient()


@pytest.fixture()
def client(session_factory, fake_users, fake_communities, fake_suppliers):
    """Cliente con Users, Communities y Suppliers simulados."""
    app.dependency_overrides[get_db] = _override_db(session_factory)
    app.dependency_overrides[get_token_validator] = lambda: None  # sin JWT: ver test_auth.py
    app.dependency_overrides[get_users_client] = lambda: fake_users
    app.dependency_overrides[get_communities_public] = lambda: fake_communities
    app.dependency_overrides[get_suppliers_client] = lambda: fake_suppliers

    yield TestClient(app)

    app.dependency_overrides.clear()


@pytest.fixture()
def users_mocked_client(session_factory, fake_users, fake_suppliers):
    """Users y Suppliers simulados: Communities usa su composición real."""
    app.dependency_overrides[get_db] = _override_db(session_factory)
    app.dependency_overrides[get_token_validator] = lambda: None  # sin JWT: ver test_auth.py
    app.dependency_overrides[get_users_client] = lambda: fake_users
    app.dependency_overrides[get_suppliers_client] = lambda: fake_suppliers

    yield TestClient(app)

    app.dependency_overrides.clear()


@pytest.fixture()
def plain_client(session_factory):
    """Cliente con la composición real de dependencias (sin simulaciones)."""
    app.dependency_overrides[get_db] = _override_db(session_factory)
    app.dependency_overrides[get_token_validator] = lambda: None  # sin JWT: ver test_auth.py

    yield TestClient(app)

    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(fake_users):
    def _make_user(active: bool = True) -> UUID:
        return fake_users.add_user(active=active)

    return _make_user


@pytest.fixture()
def make_community(session_factory, fake_communities):
    """Crea una comunidad real (FK) y registra sus miembros en el simulado."""

    def _make_community(name="Comunidad de prueba", members=()) -> UUID:
        with session_factory() as db:
            community = community_repository.create(
                db,
                Community(name=name, description=None, location="Concepción"),
            )
            community_id = community.id

        fake_communities.add_community(community_id)

        for user_id, role in members:
            fake_communities.add_member(user_id, community_id, role)

        return community_id

    return _make_community
