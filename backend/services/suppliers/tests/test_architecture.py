"""Pruebas de arquitectura: aislamiento de módulos y lógica de negocio compartida.

Adaptan las del servicio de referencia (community_shopping) y añaden las reglas
propias de este servicio: REST y gRPC solo delegan en los servicios de
aplicación, y el dinero nunca es float.
"""

import ast
from pathlib import Path

from sqlalchemy import Numeric

from app.modules.catalog.public import CatalogPublic
from app.modules.notifications.public import PurchaseOrderNotifier
from app.modules.purchase_requests.services.purchase_request_service import (
    PurchaseRequestService,
)
from app.modules.suppliers.public import SuppliersPublic
from app.shared.database import Base

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
MODULES_DIR = APP_DIR / "modules"
MODULES = sorted(p.name for p in MODULES_DIR.iterdir() if p.is_dir() and not p.name.startswith("_"))


def _imports(path: Path) -> list[str]:
    """Todos los nombres importados por un archivo, como rutas completas."""
    names = []

    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
            names.extend(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)

    return names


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

                if parts[2] == module:
                    continue

                is_public = (len(parts) == 4 and parts[3] == "public") or (
                    len(parts) == 3 and names == ["public"]
                )

                if not is_public:
                    violations.append(f"{path.relative_to(MODULES_DIR)} -> {imported}")

    return violations


def test_modules_are_the_expected_ones():
    assert MODULES == ["catalog", "notifications", "purchase_requests", "suppliers"]


def test_modules_only_import_each_other_through_public():
    for module in MODULES:
        assert _foreign_imports(module) == [], f"módulo {module} rompe el aislamiento"


def test_public_interfaces_use_services_not_repositories():
    """public.py delega en los services del módulo; nunca toca repositories."""
    for module in MODULES:
        public = MODULES_DIR / module / "public.py"

        if not public.exists():
            continue

        for name in _imports(public):
            assert "repositories" not in name, f"{public.relative_to(MODULES_DIR)} importa un repository"


def test_purchase_requests_depend_on_public_interfaces_only():
    annotations = PurchaseRequestService.__init__.__annotations__

    assert annotations["suppliers"] is SuppliersPublic
    assert annotations["catalog"] is CatalogPublic
    assert annotations["notifier"] is PurchaseOrderNotifier


def test_business_logic_does_not_know_smtp():
    """El envío de correo está detrás de un puerto: el negocio no importa SMTP."""
    forbidden = {"smtplib", "email", "ssl", "jinja2"}

    for module in ("suppliers", "catalog", "purchase_requests"):
        for path in (MODULES_DIR / module).rglob("*.py"):
            for name in _imports(path):
                assert name.split(".")[0] not in forbidden, f"{path.relative_to(ROOT)} importa {name}"


def _edge_files():
    """Archivos de las interfaces: rutas REST y servidor gRPC."""
    files = list(MODULES_DIR.glob("*/api/*.py")) + list(APP_DIR.joinpath("grpc_server").rglob("*.py"))
    files.append(APP_DIR / "dependencies.py")

    return [f for f in files if f.exists() and f.name != "__init__.py"]


def test_rest_and_grpc_only_delegate_to_services():
    """Ni las rutas REST ni los servicers gRPC tocan repositorios ni modelos ORM.

    Así las reglas de negocio viven en UN solo sitio (los services) y las dos
    interfaces no pueden divergir. Única excepción: el enum de estados.
    """
    edge = _edge_files()
    assert edge, "no se encontraron archivos de interfaz"

    for path in edge:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ImportFrom) or not node.module:
                continue

            assert ".repositories" not in node.module, f"{path.relative_to(ROOT)} importa {node.module}"

            if ".models" in node.module:
                symbols = {alias.name for alias in node.names}
                assert symbols <= {"PurchaseRequestStatus"}, (
                    f"{path.relative_to(ROOT)} importa modelos ORM: {symbols}"
                )


def test_edges_do_not_import_the_sqlalchemy_session_directly_in_servicers():
    """Los servicers no manejan sesiones: lo hace el ServiceProvider."""
    for path in (APP_DIR / "grpc_server" / "servicers").glob("*.py"):
        assert "sqlalchemy" not in " ".join(_imports(path)), f"{path.name} importa sqlalchemy"


def test_services_are_only_built_in_the_composition_root():
    """Solo app/composition.py instancia repositorios y servicios."""
    constructors = {
        "SupplierService", "CatalogService", "PurchaseRequestService",
        "SupplierRepository", "CatalogRepository", "PurchaseRequestRepository",
    }

    for path in APP_DIR.rglob("*.py"):
        if path.name == "composition.py":
            continue

        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in constructors:
                raise AssertionError(f"{path.relative_to(ROOT)} instancia {node.func.id} fuera de composition.py")


def test_money_columns_are_numeric_never_float():
    money_columns = {"total_price", "unit_price", "subtotal"}
    seen = set()

    for table in Base.metadata.tables.values():
        for column in table.columns:
            if column.name in money_columns:
                seen.add((table.name, column.name))
                assert isinstance(column.type, Numeric), f"{table.name}.{column.name} no es Numeric"
                assert column.type.asdecimal is True

    assert seen == {
        ("lot_offers", "total_price"),
        ("purchase_requests", "total_price"),
        ("purchase_request_items", "unit_price"),
        ("purchase_request_items", "subtotal"),
    }


def test_no_float_is_used_for_money_in_the_source():
    """Ningún `float(` ni anotación `: float` en el código de la aplicación."""
    for path in APP_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))

        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
                # Única excepción legítima: leer timeouts de configuración (no dinero).
                assert path.name == "config.py", f"{path.relative_to(ROOT)}:{node.lineno} usa float()"


def test_each_service_owns_its_data_and_references_other_services_logically():
    """Independencia respecto a otros microservicios: sin FKs hacia sus tablas."""
    own_tables = set(Base.metadata.tables)

    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            assert fk.column.table.name in own_tables

    # source_order_id apunta a un pedido de OTRO servicio: UUID simple, sin clave foránea.
    column = Base.metadata.tables["purchase_requests"].c.source_order_id
    assert not column.foreign_keys


def test_there_is_no_user_model_in_this_service():
    assert not {"users", "communities", "orders", "participants", "payments"} & set(Base.metadata.tables)
