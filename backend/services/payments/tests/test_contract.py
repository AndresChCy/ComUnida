"""El código debe cumplir docs/openapi.yaml."""

from pathlib import Path

import pytest
import yaml

from app.main import app

CONTRACT_PATH = Path(__file__).resolve().parents[1] / "docs" / "openapi.yaml"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}
FRAMEWORK_SCHEMAS = {"HTTPValidationError", "ValidationError"}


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


def test_operations_match_the_contract(contract, live):
    assert _operations(contract).keys() == _operations(live).keys()


def test_operation_ids_and_status_codes_match(contract, live):
    contract_ops = _operations(contract)

    for key, live_op in _operations(live).items():
        assert live_op["operationId"] == contract_ops[key]["operationId"], key
        assert set(live_op["responses"]) == set(contract_ops[key]["responses"]), key


def test_schemas_match(contract, live):
    live_schemas = live["components"]["schemas"]

    for name, expected in contract["components"]["schemas"].items():
        if name in FRAMEWORK_SCHEMAS:
            continue

        assert name in live_schemas, name
        actual = live_schemas[name]

        if "enum" in expected:
            assert set(actual["enum"]) == set(expected["enum"]), name
            continue

        assert set(actual.get("properties", {})) == set(expected["properties"]), name
        assert set(actual.get("required", [])) == set(expected.get("required", [])), name

    assert set(live_schemas) - set(contract["components"]["schemas"]) == set()
