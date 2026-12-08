import os
from uuid import UUID, uuid4

# Las pruebas nunca deben tocar la base de datos real: se fuerza SQLite en
# memoria antes de importar la aplicación (que crea su engine al importarse).
os.environ["DATABASE_URL"] = "sqlite+pysqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.modules.catalog.models  # noqa: E402,F401
import app.modules.communities.models  # noqa: E402,F401
import app.modules.orders.models  # noqa: E402,F401
import app.modules.payments.models  # noqa: E402,F401
from app.dependencies import get_communities_public, get_users_client  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.catalog.models import Product, ProductLot, ProductUnit  # noqa: E402
from app.modules.communities.models.community import Community  # noqa: E402
from app.modules.communities.public import (  # noqa: E402
    CommunitiesPublic,
    CommunityRole,
)
from app.modules.communities.repositories import community_repository  # noqa: E402
from app.shared.database import Base, get_db  # noqa: E402

API = "/api/v1"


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
def client(session_factory, fake_users, fake_communities):
    """Cliente con Users y Communities simulados."""
    app.dependency_overrides[get_db] = _override_db(session_factory)
    app.dependency_overrides[get_users_client] = lambda: fake_users
    app.dependency_overrides[get_communities_public] = lambda: fake_communities

    yield TestClient(app)

    app.dependency_overrides.clear()


@pytest.fixture()
def users_mocked_client(session_factory, fake_users):
    """Solo Users simulado: Communities usa su composición real."""
    app.dependency_overrides[get_db] = _override_db(session_factory)
    app.dependency_overrides[get_users_client] = lambda: fake_users

    yield TestClient(app)

    app.dependency_overrides.clear()


@pytest.fixture()
def plain_client(session_factory):
    """Cliente con la composición real de dependencias (sin simulaciones)."""
    app.dependency_overrides[get_db] = _override_db(session_factory)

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


@pytest.fixture()
def make_product(session_factory):
    """Inserta un producto en el catálogo y devuelve su id."""

    def _make_product(
        product_id="arroz",
        name="Arroz",
        unit=ProductUnit.UNIT,
        lot_units=30,
        lot_price=90_000,
        category="Abarrotes",
        extra_lots=(),
        **extra,
    ) -> str:
        """Crea un producto con un lote (y `extra_lots`: tuplas (unidades, precio))."""
        lots = [(lot_units, lot_price), *extra_lots]

        with session_factory() as db:
            db.add(
                Product(
                    id=product_id,
                    name=name,
                    category=category,
                    unit=unit,
                    lots=[
                        ProductLot(id=f"{product_id}-lote-{units}", units=units, price=price)
                        for units, price in lots
                    ],
                    **extra,
                )
            )
            db.commit()

        return product_id

    return _make_product
