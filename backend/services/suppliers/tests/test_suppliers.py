"""Proveedores: registro, edición, listado y desactivación (lógica de negocio)."""

from uuid import uuid4

import pytest

from app.shared.exceptions import BusinessRuleViolation, NotFoundError


def _create(services, **overrides):
    data = {"name": "Mayorista Sur", "email": "ventas@mayoristasur.cl"}
    data.update(overrides)

    return services.suppliers.create_supplier(**data)


def test_register_supplier(services):
    supplier = _create(services, rut="76.123.456-7", phone="+56 41 222 3333", address="Av. Chacabuco 100")

    assert supplier.id is not None
    assert supplier.name == "Mayorista Sur"
    assert supplier.rut == "76.123.456-7"
    assert supplier.is_active is True
    assert supplier.created_at is not None


def test_optional_fields_can_be_omitted(services):
    supplier = _create(services)

    assert supplier.rut is None and supplier.phone is None and supplier.address is None


def test_text_is_trimmed_and_blank_optionals_become_none(services):
    supplier = _create(services, name="  Mayorista Sur  ", rut="   ")

    assert supplier.name == "Mayorista Sur"
    assert supplier.rut is None


@pytest.mark.parametrize("overrides", [
    {"name": ""},
    {"name": "   "},
    {"name": "x" * 151},
    {"email": "no-es-un-correo"},
    {"email": "a@b"},
    {"email": "con espacio@dominio.cl"},
    {"email": "a@b.cl\nBcc: otro@x.cl"},
])
def test_invalid_supplier_data_is_rejected(services, overrides):
    with pytest.raises(BusinessRuleViolation):
        _create(services, **overrides)


def test_get_supplier(services):
    created = _create(services)

    assert services.suppliers.get_supplier(created.id).email == "ventas@mayoristasur.cl"


def test_get_unknown_supplier_is_not_found(services):
    with pytest.raises(NotFoundError):
        services.suppliers.get_supplier(uuid4())


def test_edit_supplier_changes_only_given_fields(services):
    supplier = _create(services, phone="123", address="Calle 1")

    updated = services.suppliers.update_supplier(supplier.id, {"name": "Mayorista Sur SpA", "phone": "999"})

    assert updated.name == "Mayorista Sur SpA"
    assert updated.phone == "999"
    assert updated.address == "Calle 1"          # no tocado
    assert updated.email == "ventas@mayoristasur.cl"


def test_edit_can_clear_an_optional_field(services):
    supplier = _create(services, phone="123")

    assert services.suppliers.update_supplier(supplier.id, {"phone": None}).phone is None
    assert services.suppliers.update_supplier(supplier.id, {"address": ""}).address is None


@pytest.mark.parametrize("changes", [
    {},                                  # nada que actualizar
    {"unknown": "x"},                    # campo inexistente
    {"id": "otro"},                      # el id no se edita
    {"name": ""},
    {"email": "malo"},
    {"is_active": "yes"},                # debe ser booleano
])
def test_invalid_edits_are_rejected(services, changes):
    supplier = _create(services)

    with pytest.raises(BusinessRuleViolation):
        services.suppliers.update_supplier(supplier.id, changes)


def test_edit_unknown_supplier_is_not_found(services):
    with pytest.raises(NotFoundError):
        services.suppliers.update_supplier(uuid4(), {"name": "X"})


def test_deactivate_keeps_the_record(services):
    supplier = _create(services)

    deactivated = services.suppliers.deactivate_supplier(supplier.id)

    assert deactivated.is_active is False
    assert services.suppliers.get_supplier(supplier.id).name == "Mayorista Sur"   # no se borró


def test_deactivate_is_idempotent(services):
    supplier = _create(services)

    services.suppliers.deactivate_supplier(supplier.id)

    assert services.suppliers.deactivate_supplier(supplier.id).is_active is False


def test_supplier_can_be_reactivated(services):
    supplier = _create(services)
    services.suppliers.deactivate_supplier(supplier.id)

    assert services.suppliers.update_supplier(supplier.id, {"is_active": True}).is_active is True


def test_list_hides_inactive_by_default(services):
    active = _create(services, name="Activo")
    inactive = _create(services, name="Inactivo")
    services.suppliers.deactivate_supplier(inactive.id)

    assert [s.id for s in services.suppliers.list_suppliers()] == [active.id]
    assert {s.id for s in services.suppliers.list_suppliers(include_inactive=True)} == {active.id, inactive.id}


def test_list_is_ordered_and_paginated(services):
    for name in ["Charlie", "Alfa", "Bravo"]:
        _create(services, name=name)

    assert [s.name for s in services.suppliers.list_suppliers()] == ["Alfa", "Bravo", "Charlie"]
    assert [s.name for s in services.suppliers.list_suppliers(limit=2, offset=1)] == ["Bravo", "Charlie"]


@pytest.mark.parametrize("limit,offset", [(501, 0), (-1, 0), (10, -1)])
def test_invalid_pagination_is_rejected(services, limit, offset):
    with pytest.raises(BusinessRuleViolation):
        services.suppliers.list_suppliers(limit=limit, offset=offset)
