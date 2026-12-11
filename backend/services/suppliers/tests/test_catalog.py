"""Catálogo: productos y ofertas de lote (lógica de negocio)."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.shared.exceptions import BusinessRuleViolation, NotFoundError


def _supplier(services, name="Mayorista Sur"):
    return services.suppliers.create_supplier(name=name, email="ventas@x.cl")


def _product(services, supplier_id, **overrides):
    data = {"name": "Arroz grado 1", "brand": "Tucapel", "category": "Granos"}
    data.update(overrides)

    return services.catalog.create_product(supplier_id, **data)


def _offer(services, product_id, **overrides):
    data = {"quantity": 10, "unit_of_measure": "bolsa", "unit_content": "1",
            "content_unit": "kg", "total_price": "8000"}
    data.update(overrides)

    return services.catalog.create_offer(product_id, **data)


# ----------------------------------------------------------------- productos

def test_create_product_for_a_supplier(services):
    supplier = _supplier(services)

    product = _product(services, supplier.id, description="Grado 1")

    assert product.supplier.id == supplier.id
    assert product.supplier.name == "Mayorista Sur"
    assert (product.name, product.brand, product.category) == ("Arroz grado 1", "Tucapel", "Granos")
    assert product.is_active is True and product.offers == []


def test_product_requires_an_existing_supplier(services):
    with pytest.raises(NotFoundError):
        _product(services, uuid4())


def test_invalid_product_data_is_rejected(services):
    supplier = _supplier(services)

    with pytest.raises(BusinessRuleViolation):
        _product(services, supplier.id, name="  ")


def test_edit_product(services):
    product = _product(services, _supplier(services).id)

    updated = services.catalog.update_product(product.id, {"brand": "Miraflores", "category": None})

    assert updated.brand == "Miraflores"
    assert updated.category is None
    assert updated.name == "Arroz grado 1"


def test_product_cannot_change_supplier(services):
    product = _product(services, _supplier(services).id)

    with pytest.raises(BusinessRuleViolation):
        services.catalog.update_product(product.id, {"supplier_id": str(uuid4())})


def test_deactivate_product_keeps_it_and_its_offers(services):
    product = _product(services, _supplier(services).id)
    offer = _offer(services, product.id)

    deactivated = services.catalog.deactivate_product(product.id)

    assert deactivated.is_active is False
    assert [o.id for o in deactivated.offers] == [offer.id]          # historial intacto
    assert services.catalog.deactivate_product(product.id).is_active is False   # idempotente


# -------------------------------------------------------------------- ofertas

def test_a_product_can_have_several_independent_offers(services):
    """El ejemplo del enunciado: 10 bolsas a $8.000 y 100 bolsas a $72.000."""
    product = _product(services, _supplier(services).id)

    small = _offer(services, product.id, quantity=10, total_price="8000")
    large = _offer(services, product.id, quantity=100, total_price="72000")

    assert small.id != large.id
    view = services.catalog.get_product(product.id)
    assert [(o.quantity, o.total_price) for o in view.offers] == [
        (10, Decimal("8000.00")), (100, Decimal("72000.00")),
    ]


def test_offer_distinguishes_quantity_content_and_price(services):
    product = _product(services, _supplier(services).id)

    offer = _offer(services, product.id, quantity=12, unit_of_measure="botella",
                   unit_content="0.5", content_unit="L", total_price="9600")

    assert offer.quantity == 12                       # unidades del lote
    assert offer.unit_content == Decimal("0.500")     # contenido de cada unidad
    assert offer.total_price == Decimal("9600.00")    # precio de todo el lote
    assert offer.currency == "CLP"                    # moneda por defecto


def test_offer_content_is_optional(services):
    product = _product(services, _supplier(services).id)

    offer = _offer(services, product.id, unit_content=None, content_unit=None)

    assert offer.unit_content is None and offer.content_unit is None


def test_offer_for_unknown_product_is_rejected(services):
    with pytest.raises(NotFoundError):
        _offer(services, uuid4())


@pytest.mark.parametrize("overrides", [
    {"quantity": 0},
    {"quantity": -5},
    {"quantity": "10"},                       # debe ser entero
    {"quantity": 1.5},
    {"total_price": "-1"},                    # los precios no pueden ser negativos
    {"total_price": "abc"},
    {"total_price": 8000.5},                  # nunca float
    {"total_price": "8000.555"},              # más de 2 decimales: no se redondea en silencio
    {"total_price": "NaN"},
    {"total_price": "Infinity"},
    {"total_price": "1" * 20},
    {"unit_content": "0", "content_unit": "kg"},
    {"unit_content": "-1", "content_unit": "kg"},
    {"unit_content": "1.0005", "content_unit": "kg"},
    {"unit_content": "1", "content_unit": None},       # el contenido y su unidad van juntos
    {"unit_content": None, "content_unit": "kg"},
    {"unit_of_measure": ""},
    {"currency": "PESOS"},
    {"currency": "12"},
])
def test_invalid_offers_are_rejected(services, overrides):
    product = _product(services, _supplier(services).id)

    with pytest.raises(BusinessRuleViolation):
        _offer(services, product.id, **overrides)


def test_free_offer_is_allowed_but_not_negative(services):
    product = _product(services, _supplier(services).id)

    assert _offer(services, product.id, total_price="0").total_price == Decimal("0.00")


def test_price_accepts_decimal_and_integer_types(services):
    product = _product(services, _supplier(services).id)

    assert _offer(services, product.id, total_price=Decimal("1234.50")).total_price == Decimal("1234.50")
    assert _offer(services, product.id, total_price=500).total_price == Decimal("500.00")


def test_currency_is_normalized(services):
    product = _product(services, _supplier(services).id)

    assert _offer(services, product.id, currency="usd").currency == "USD"


def test_edit_offer(services):
    offer = _offer(services, _product(services, _supplier(services).id).id)

    updated = services.catalog.update_offer(offer.id, {"total_price": "8500", "quantity": 12})

    assert updated.total_price == Decimal("8500.00")
    assert updated.quantity == 12
    assert updated.unit_of_measure == "bolsa"


def test_edit_cannot_break_the_content_pair(services):
    offer = _offer(services, _product(services, _supplier(services).id).id)

    with pytest.raises(BusinessRuleViolation):
        services.catalog.update_offer(offer.id, {"content_unit": None})   # dejaría unit_content huérfano

    cleared = services.catalog.update_offer(offer.id, {"unit_content": "", "content_unit": ""})
    assert cleared.unit_content is None and cleared.content_unit is None


@pytest.mark.parametrize("changes", [{}, {"product_id": "x"}, {"total_price": "-3"}, {"quantity": 0}])
def test_invalid_offer_edits_are_rejected(services, changes):
    offer = _offer(services, _product(services, _supplier(services).id).id)

    with pytest.raises(BusinessRuleViolation):
        services.catalog.update_offer(offer.id, changes)


def test_edit_unknown_offer_is_not_found(services):
    with pytest.raises(NotFoundError):
        services.catalog.update_offer(uuid4(), {"total_price": "1"})


def test_deactivate_offer_keeps_the_record(services):
    product = _product(services, _supplier(services).id)
    offer = _offer(services, product.id)

    assert services.catalog.deactivate_offer(offer.id).is_active is False
    assert services.catalog.deactivate_offer(offer.id).is_active is False     # idempotente
    assert [o.id for o in services.catalog.get_product(product.id, include_inactive=True).offers] == [offer.id]


# ---------------------------------------------------------------- consulta

def test_get_product_shows_only_active_offers_by_default(services):
    product = _product(services, _supplier(services).id)
    active = _offer(services, product.id, quantity=10)
    inactive = _offer(services, product.id, quantity=100)
    services.catalog.deactivate_offer(inactive.id)

    assert [o.id for o in services.catalog.get_product(product.id).offers] == [active.id]
    assert {o.id for o in services.catalog.get_product(product.id, include_inactive=True).offers} == {active.id, inactive.id}


def test_inactive_product_is_hidden_unless_requested(services):
    product = _product(services, _supplier(services).id)
    _offer(services, product.id)
    services.catalog.deactivate_product(product.id)

    with pytest.raises(NotFoundError):
        services.catalog.get_product(product.id)

    assert services.catalog.get_product(product.id, include_inactive=True).is_active is False


def test_unknown_product_is_not_found(services):
    with pytest.raises(NotFoundError):
        services.catalog.get_product(uuid4())


def test_catalog_unifies_all_suppliers_and_identifies_each_one(services):
    s1, s2 = _supplier(services, "Mayorista Sur"), _supplier(services, "Distribuidora Norte")
    p1 = _product(services, s1.id)
    p2 = _product(services, s2.id)            # mismo nombre y marca, otro proveedor
    _offer(services, p1.id, total_price="8000")
    _offer(services, p2.id, total_price="7500")

    catalog = services.catalog.list_catalog()

    # No se agrupan productos de distintos proveedores, aunque coincidan.
    assert len(catalog) == 2
    assert {(v.id, v.supplier.id, v.supplier.name) for v in catalog} == {
        (p1.id, s1.id, "Mayorista Sur"),
        (p2.id, s2.id, "Distribuidora Norte"),
    }


def test_catalog_filters(services):
    s1, s2 = _supplier(services, "Sur"), _supplier(services, "Norte")
    rice = _product(services, s1.id, name="Arroz grado 1", category="Granos")
    oil = _product(services, s1.id, name="Aceite de maravilla", category="Aceites", brand="Chef")
    other = _product(services, s2.id, name="Arroz integral", category="Granos")
    for product in (rice, oil, other):
        _offer(services, product.id)

    ids = lambda **f: {v.id for v in services.catalog.list_catalog(**f)}   # noqa: E731

    assert ids(supplier_id=s1.id) == {rice.id, oil.id}
    assert ids(category="granos") == {rice.id, other.id}          # sin distinguir mayúsculas
    assert ids(name="arroz") == {rice.id, other.id}                # "contiene"
    assert ids(name="ARROZ", supplier_id=s2.id) == {other.id}      # filtros combinados
    assert ids(name="%") == set()                                  # % es literal, no comodín
    assert ids(name="zzz") == set()


def test_default_catalog_only_shows_what_can_be_bought(services):
    sup = _supplier(services)
    live = _product(services, sup.id, name="Activo")
    _offer(services, live.id)
    no_offers = _product(services, sup.id, name="Sin ofertas")
    all_inactive = _product(services, sup.id, name="Ofertas inactivas")
    services.catalog.deactivate_offer(_offer(services, all_inactive.id).id)
    inactive_product = _product(services, sup.id, name="Producto inactivo")
    _offer(services, inactive_product.id)
    services.catalog.deactivate_product(inactive_product.id)

    assert [v.id for v in services.catalog.list_catalog()] == [live.id]
    assert {v.id for v in services.catalog.list_catalog(include_inactive=True)} == {
        live.id, no_offers.id, all_inactive.id, inactive_product.id,
    }


def test_inactive_supplier_disappears_from_default_catalog(services):
    sup = _supplier(services)
    product = _product(services, sup.id)
    _offer(services, product.id)
    services.suppliers.deactivate_supplier(sup.id)

    assert services.catalog.list_catalog() == []
    assert [v.id for v in services.catalog.list_catalog(include_inactive=True)] == [product.id]
    with pytest.raises(NotFoundError):
        services.catalog.get_product(product.id)


def test_catalog_pagination(services):
    sup = _supplier(services)
    for name in ["C", "A", "B"]:
        _offer(services, _product(services, sup.id, name=name).id)

    assert [v.name for v in services.catalog.list_catalog(limit=2)] == ["A", "B"]
    assert [v.name for v in services.catalog.list_catalog(limit=2, offset=2)] == ["C"]


def test_purchasable_offers_report_current_commercial_data(services, scenario):
    offers = {o.id: o for o in services.catalog.get_purchasable_offers([scenario.small.id, scenario.large.id, uuid4()])}

    assert set(offers) == {scenario.small.id, scenario.large.id}      # la inexistente simplemente falta
    small = offers[scenario.small.id]
    assert (small.product_name, small.lot_quantity, small.total_price) == ("Arroz grado 1", 10, Decimal("8000.00"))
    assert small.supplier_id == scenario.supplier.id and small.is_active is True


def test_offer_of_an_inactive_product_is_not_purchasable(services, scenario):
    services.catalog.deactivate_product(scenario.product.id)

    assert all(o.is_active is False for o in services.catalog.get_purchasable_offers([scenario.small.id]))
