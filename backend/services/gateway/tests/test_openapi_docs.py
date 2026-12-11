"""La documentación (docs/openapi.yaml) no puede desviarse del enrutamiento real del gateway.

* Toda ruta documentada debe resolver a un microservicio, con el acceso que declara el contrato
  (`security: []` = público, `/admin` = administrador, el resto = usuario con JWT).
* El documento debe ser OpenAPI 3.1 válido y sus `operationId` únicos.
"""

import re
from pathlib import Path

import pytest

from app.routing import Access, resolve

yaml = pytest.importorskip("yaml")

DOCS = Path(__file__).resolve().parents[1] / "docs" / "openapi.yaml"
UUID = "11111111-1111-4111-8111-111111111111"
# Las sirve el propio gateway (no pasan por la tabla de enrutamiento).
OWN = {"/health", "/health/ready", "/api/v1/me/overview"}
METHODS = {"get", "post", "put", "patch", "delete"}


@pytest.fixture(scope="module")
def spec():
    return yaml.safe_load(DOCS.read_text())


def operations(spec):
    for path, item in spec["paths"].items():
        for method, op in item.items():
            if method in METHODS:
                yield method, path, op


def test_document_is_valid_openapi(spec):
    validator = pytest.importorskip("openapi_spec_validator")
    validator.validate(spec)


def test_operation_ids_are_unique(spec):
    ids = [op["operationId"] for _, _, op in operations(spec)]

    assert len(ids) == len(set(ids))


def test_every_documented_route_resolves_with_the_documented_access(spec):
    checked = 0

    for method, path, op in operations(spec):
        if path in OWN:
            continue

        concrete = re.sub(r"\{[^}]+\}", UUID, path)
        route = resolve(concrete)

        assert route is not None, f"{method.upper()} {path} está documentada pero el gateway responde 404"

        if op.get("security") == []:
            expected = Access.PUBLIC
        elif path.startswith("/api/v1/admin/"):
            expected = Access.ADMIN
        else:
            expected = Access.USER

        assert route.access is expected, f"{method.upper()} {path}: acceso {route.access}, documentado {expected}"
        checked += 1

    assert checked > 50


def test_internal_routes_are_not_documented(spec):
    for path in spec["paths"]:
        assert "/internal" not in path and "service-token" not in path


def test_references_resolve(spec):
    components = spec["components"]
    missing = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "$ref" and isinstance(value, str) and value.startswith("#/components/"):
                    _, _, kind, name = value.split("/")

                    if name not in components.get(kind, {}):
                        missing.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(spec)

    assert not missing, sorted(set(missing))
