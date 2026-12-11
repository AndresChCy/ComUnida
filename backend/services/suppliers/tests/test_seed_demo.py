"""Catálogo de demostración: se carga completo y es idempotente."""

import importlib.util
from decimal import Decimal
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "seed_demo.py"


def _load():
    spec = importlib.util.spec_from_file_location("seed_demo", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


def test_seed_creates_suppliers_products_and_lots(services):
    seed = _load()

    products = seed.seed_demo_catalog(services)

    assert len(products) == 6
    assert {p.supplier.name for p in products} == {"Mayorista Sur", "Distribuidora Norte"}
    rice = next(p for p in products if p.name == "Arroz grado 1")
    assert [(o.quantity, o.total_price) for o in rice.offers] == [
        (10, Decimal("8000.00")), (100, Decimal("72000.00"))]       # el ejemplo del enunciado
    assert len(services.catalog.list_catalog()) == 6                  # todo es comprable


def test_seed_is_idempotent(services):
    seed = _load()

    first = seed.seed_demo_catalog(services)
    second = seed.seed_demo_catalog(services)

    assert [p.id for p in first] == [p.id for p in second]
    assert len(services.suppliers.list_suppliers(include_inactive=True)) == 2
    assert len(services.catalog.list_catalog(include_inactive=True)) == 6
    assert all(len(p.offers) >= 1 for p in services.catalog.list_catalog())


def test_seeded_products_can_be_purchased(services, notifier):
    from app.modules.purchase_requests.services.purchase_request_service import PurchaseItemInput

    seed = _load()
    rice = next(p for p in seed.seed_demo_catalog(services) if p.name == "Arroz grado 1")

    request = services.purchases.create_purchase_request(
        supplier_id=rice.supplier.id, delivery_address="Av. 1", contact_email="a@b.cl",
        items=[PurchaseItemInput(rice.offers[0].id, 2)])

    assert request.total_price == Decimal("16000.00")
