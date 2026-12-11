"""El código debe cumplir docs/openapi.yaml.

Compara el contrato con el OpenAPI que genera la aplicación. Las operaciones y
esquemas marcados `x-implementation-status: pending` forman parte del contrato
pero aún no existen: se admiten presentes o ausentes.
"""

from pathlib import Path

import pytest
import yaml

from app.main import app

CONTRACT_PATH = Path(__file__).resolve().parents[1] / "docs" / "openapi.yaml"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
# Esquemas de FastAPI, no definidos por nosotros: su forma exacta varía por versión.
FRAMEWORK_SCHEMAS = {"HTTPValidationError", "ValidationError"}


def _is_pending(node: dict) -> bool:
    return node.get("x-implementation-status") == "pending"


@pytest.fixture(scope="module")
def contract() -> dict:
    return yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def live() -> dict:
    return app.openapi()


def _operations(spec: dict) -> dict[tuple[str, str], dict]:
    return {
        (method.upper(), path): operation
        for path, item in spec["paths"].items()
        for method, operation in item.items()
        if method in HTTP_METHODS
    }


def test_implemented_operations_match_the_contract(contract, live):
    contract_ops = _operations(contract)
    live_ops = _operations(live)

    required = {key for key, op in contract_ops.items() if not _is_pending(op)}

    assert required - live_ops.keys() == set(), "operaciones del contrato sin implementar"
    assert live_ops.keys() - contract_ops.keys() == set(), "operaciones no documentadas en el contrato"


def test_operation_ids_match(contract, live):
    contract_ops = _operations(contract)

    for key, live_op in _operations(live).items():
        assert live_op["operationId"] == contract_ops[key]["operationId"], key


def test_status_codes_match(contract, live):
    contract_ops = _operations(contract)

    for key, live_op in _operations(live).items():
        assert set(live_op["responses"]) == set(contract_ops[key]["responses"]), key


def test_schemas_match(contract, live):
    contract_schemas = contract["components"]["schemas"]
    live_schemas = live["components"]["schemas"]

    for name, expected in contract_schemas.items():
        if _is_pending(expected) or name in FRAMEWORK_SCHEMAS:
            continue

        # Valores reutilizables que la app expresa en línea, no como componente.
        if name in {"AmountInput", "AmountOutput", "PriceOutput"}:
            continue

        assert name in live_schemas, f"esquema {name} ausente en la aplicación"
        actual = live_schemas[name]

        if "enum" in expected:
            assert set(actual["enum"]) == set(expected["enum"]), name
            continue

        assert set(actual.get("properties", {})) == set(expected["properties"]), name
        assert set(actual.get("required", [])) == set(expected["required"]), name


def test_app_does_not_expose_undocumented_schemas(contract, live):
    documented = set(contract["components"]["schemas"])

    assert set(live["components"]["schemas"]) - documented == set()


def test_pending_markers_are_explicit(contract):
    """Una operación pendiente debe declararlo; así el test sabe qué exigir."""
    for (method, path), operation in _operations(contract).items():
        if _is_pending(operation):
            assert operation.get("operationId"), (method, path)


def test_users_service_contract_is_valid_and_minimal():
    path = CONTRACT_PATH.with_name("users-service.openapi.yaml")
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))

    summary = spec["components"]["schemas"]["UserStatus"]
    assert set(summary["required"]) == {"id", "is_active"}
    assert "get" in spec["paths"]["/api/v1/internal/users/{user_id}"]
    assert "post" in spec["paths"]["/api/v1/auth/service-token"]
    assert "get" in spec["paths"]["/api/v1/privacy/erasures"]


def test_remote_client_uses_the_paths_of_the_users_contract():
    """El cliente real debe llamar exactamente a lo que el contrato dice."""
    from app.shared import privacy_sync, users_client

    spec = yaml.safe_load(
        CONTRACT_PATH.with_name("users-service.openapi.yaml").read_text(encoding="utf-8")
    )

    assert users_client._STATUS_PATH.replace("{user_id}", "{user_id}") in spec["paths"]
    assert users_client._TOKEN_PATH in spec["paths"]
    assert privacy_sync._FEED_PATH in spec["paths"]
