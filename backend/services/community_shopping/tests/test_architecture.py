"""Pruebas de aislamiento entre módulos.

Verifican que Orders habla con Communities/Users solo a través de `public.py`
y que lo hace de verdad al ejecutar operaciones.
"""

import ast
from pathlib import Path

from app.modules.communities.public import CommunitiesPublic
from app.modules.orders.services.order_service import OrderService
from app.shared.database import Base
from app.shared.suppliers_client import SuppliersClient
from app.shared.users_client import UsersClient
from tests.conftest import API, future_closing

MODULES_DIR = Path(__file__).resolve().parents[1] / "app" / "modules"
MODULES = sorted(p.name for p in MODULES_DIR.iterdir() if p.is_dir() and not p.name.startswith("_"))


def _foreign_imports(module: str):
    """Imports de `module` hacia otros módulos que NO pasan por `public`."""
    violations = []

    for path in (MODULES_DIR / module).rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                targets = [(node.module, [alias.name for alias in node.names])]
            elif isinstance(node, ast.Import):
                targets = [(alias.name, []) for alias in node.names]
            else:
                continue

            for imported, names in targets:
                parts = imported.split(".")

                if parts[:2] != ["app", "modules"] or len(parts) < 3:
                    continue

                other = parts[2]

                if other == module:
                    continue

                is_public = (len(parts) == 4 and parts[3] == "public") or (
                    len(parts) == 3 and names == ["public"]
                )

                if not is_public:
                    violations.append(f"{path.relative_to(MODULES_DIR)} -> {imported}")

    return violations


def test_modules_only_import_each_other_through_public():
    for module in MODULES:
        assert _foreign_imports(module) == [], f"módulo {module} rompe el aislamiento"


def test_orders_depends_on_communities_public_interface():
    annotations = OrderService.__init__.__annotations__

    assert annotations["communities"] is CommunitiesPublic


def test_orders_depends_on_users_client_contract():
    assert OrderService.__init__.__annotations__["users"] is UsersClient


def test_users_module_is_not_part_of_this_service():
    assert "users" not in MODULES
    assert "users" not in Base.metadata.tables


def test_no_foreign_keys_point_to_users():
    # Users vive en otra base de datos: solo referencias lógicas (UUID).
    for table in Base.metadata.tables.values():
        for foreign_key in table.foreign_keys:
            assert foreign_key.column.table.name != "users"


def test_orders_calls_communities_through_public_interface(
    client, make_user, make_community, fake_communities, fake_users
):
    from app.modules.communities.public import CommunityRole

    user = make_user()
    community_id = make_community(members=[(user, CommunityRole.MEMBER)])

    response = client.post(
        f"{API}/orders",
        json={
            "community_id": str(community_id),
            "created_by": str(user),
            "title": "Pedido",
            "goal_amount": "10",
            "unit": "KG",
            "closing_at": future_closing(),
        },
    )

    assert response.status_code == 201
    assert ("is_active_user", user) in fake_users.calls
    called = [call[0] for call in fake_communities.calls]
    assert "community_exists" in called
    assert "is_member" in called


def test_public_interfaces_use_services_not_repositories():
    """public.py delega en los services del módulo; nunca toca repositories."""
    for module in MODULES:
        public = MODULES_DIR / module / "public.py"

        if not public.exists():
            continue

        for node in ast.walk(ast.parse(public.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported = [node.module] + [
                    f"{node.module}.{alias.name}" for alias in node.names
                ]
            elif isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            else:
                continue

            assert not any("repositories" in name for name in imported), (
                f"{public.relative_to(MODULES_DIR)} importa un repository"
            )


def test_communities_public_is_backed_by_the_service(session_factory, monkeypatch):
    """community_exists pasa por community_service (no por el repository)."""
    from uuid import uuid4

    from app.modules.communities.services import community_service

    seen = []
    monkeypatch.setattr(
        community_service,
        "get_community",
        lambda db, community_id: seen.append(community_id),
    )

    community_id = uuid4()

    with session_factory() as db:
        assert CommunitiesPublic(db).community_exists(community_id) is False

    assert seen == [community_id]


# -------------------------------------------------- integración con Suppliers

def test_orders_depends_on_the_suppliers_client_contract():
    assert OrderService.__init__.__annotations__["suppliers"] is SuppliersClient


def test_suppliers_data_lives_in_the_suppliers_service_not_here():
    """El catálogo y las solicitudes de compra son de Suppliers (otra base de datos)."""
    foreign = {"suppliers", "catalog_products", "lot_offers", "purchase_requests", "purchase_request_items"}

    assert not foreign & set(Base.metadata.tables)


def test_no_foreign_keys_point_to_suppliers():
    # Los product_id de los pedidos son referencias lógicas (texto dentro de una
    # columna JSON), no claves foráneas hacia el catálogo de otro servicio.
    allowed_targets = set(Base.metadata.tables)

    for table in Base.metadata.tables.values():
        for foreign_key in table.foreign_keys:
            assert foreign_key.column.table.name in allowed_targets

    orders = Base.metadata.tables["orders"]
    assert not any("product" in fk.parent.name for fk in orders.foreign_keys)


def test_catalog_module_is_a_stateless_read_facade():
    """Catalog no guarda nada: sin modelos ni repositorios, solo delega en Suppliers."""
    assert "catalog" in MODULES
    assert not (MODULES_DIR / "catalog" / "models").exists()
    assert not (MODULES_DIR / "catalog" / "repositories").exists()


def test_orders_calls_suppliers_through_the_client_contract(
    client, make_user, make_community, fake_suppliers
):
    from app.modules.communities.public import CommunityRole

    user = make_user()
    community_id = make_community(members=[(user, CommunityRole.MEMBER)])
    product = fake_suppliers.add_product()

    response = client.post(
        f"{API}/orders",
        json={
            "community_id": str(community_id),
            "created_by": str(user),
            "title": "Pedido",
            "items": [{"product_id": str(product.id), "goal_amount": "10", "unit": "KG"}],
            "closing_at": future_closing(),
        },
    )

    assert response.status_code == 201
    assert ("get_product", product.id) in fake_suppliers.calls
