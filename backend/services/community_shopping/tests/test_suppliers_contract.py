"""Contrato entre microservicios: este servicio y Suppliers deben seguir entendiéndose.

Suppliers define el `.proto` y sus permisos; aquí hay una copia del `.proto` y una
lista de permisos solicitados. Estas pruebas detectan la deriva entre ambos cuando
los dos servicios conviven en el mismo repositorio (si Suppliers no está al lado,
se omiten las comparaciones directas).
"""

import re
from pathlib import Path

import pytest

from app.proto import suppliers_pb2 as pb
from app.shared.suppliers_client import SUPPLIERS_SCOPES

SERVICE_DIR = Path(__file__).resolve().parents[1]
SUPPLIERS_DIR = SERVICE_DIR.parent / "suppliers"
CLIENT_SOURCE = SERVICE_DIR / "app" / "shared" / "suppliers_client.py"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")     # tolera CRLF de Windows


needs_suppliers = pytest.mark.skipif(not SUPPLIERS_DIR.exists(), reason="el servicio Suppliers no está junto a este")


@needs_suppliers
def test_the_proto_copy_is_identical_to_the_one_owned_by_suppliers():
    ours = _text(SERVICE_DIR / "app" / "proto" / "suppliers.proto")
    theirs = _text(SUPPLIERS_DIR / "app" / "proto" / "suppliers.proto")

    assert ours == theirs, (
        "app/proto/suppliers.proto difiere del de Suppliers. Copia el original "
        "(el contrato lo define Suppliers) y regenera: python scripts/generate_proto.py"
    )


def _rpcs_called() -> dict[str, set[str]]:
    """RPCs que el cliente invoca: `self._catalog.X` y `self._purchases.X`."""
    source = _text(CLIENT_SOURCE)
    services = {"_catalog": "CatalogService", "_purchases": "PurchaseService"}
    called: dict[str, set[str]] = {}

    for attribute, service in services.items():
        called[service] = set(re.findall(rf"self\.{attribute}\.(\w+)", source))

    return called


def test_every_rpc_the_client_calls_exists_in_the_proto():
    called = _rpcs_called()

    assert sum(len(methods) for methods in called.values()) >= 6        # el regex no está vacío
    for service, methods in called.items():
        declared = {m.name for m in pb.DESCRIPTOR.services_by_name[service].methods}
        assert methods <= declared, f"{service}: el cliente llama a RPCs que no existen: {methods - declared}"


@needs_suppliers
def test_requested_scopes_cover_what_suppliers_requires_for_the_rpcs_we_call():
    permissions_file = _text(SUPPLIERS_DIR / "app" / "shared" / "security.py")
    values = dict(re.findall(r'(\w+) = "([a-z]+:[a-z]+)"', permissions_file))
    interceptor = _text(SUPPLIERS_DIR / "app" / "grpc_server" / "interceptors.py")
    required_by_rpc = {
        (service, method): values[name]
        for service, method, name in re.findall(r'\.(\w+Service)/(\w+)": Permission\.(\w+)', interceptor)
    }

    for service, methods in _rpcs_called().items():
        for method in methods:
            needed = required_by_rpc[(service, method)]
            assert needed in SUPPLIERS_SCOPES, f"{service}.{method} exige '{needed}' y este servicio no lo solicita"


def test_the_scopes_requested_are_least_privilege():
    assert "catalog:write" not in SUPPLIERS_SCOPES
