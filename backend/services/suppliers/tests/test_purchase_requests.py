"""Solicitudes de compra: precios, snapshots, reglas, estados y envío."""

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import event, func, select

from app.modules.purchase_requests.models import (
    ALLOWED_TRANSITIONS,
    PurchaseRequest,
    PurchaseRequestItem,
    PurchaseRequestStatus,
)
from app.modules.purchase_requests.services.purchase_request_service import (
    MAX_ITEMS,
    PurchaseItemInput,
)
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
)

S = PurchaseRequestStatus


def _create(services, supplier, items, **overrides):
    data = {
        "supplier_id": supplier.id,
        "delivery_address": "Av. Los Carrera 1234, Concepción",
        "contact_email": "compras@comunidad.cl",
        "items": items,
    }
    data.update(overrides)

    return services.purchases.create_purchase_request(**data)


def _item(offer, lots=1):
    return PurchaseItemInput(lot_offer_id=offer.id, number_of_lots=lots)


def _draft(services, scenario, lots=1):
    return _create(services, scenario.supplier, [_item(scenario.small, lots)])


# ------------------------------------------------------------------ creación

def test_create_request_with_several_products_of_one_supplier(services, scenario):
    oil = services.catalog.create_product(scenario.supplier.id, name="Aceite", brand="Chef")
    oil_offer = services.catalog.create_offer(
        oil.id, quantity=12, unit_of_measure="botella",
        unit_content="1", content_unit="L", total_price="15000",
    )

    request = _create(
        services, scenario.supplier,
        [_item(scenario.small, 3), _item(scenario.large, 2), _item(oil_offer, 1)],
        source_order_id=uuid4(),
    )

    assert request.status == S.DRAFT
    assert request.supplier_id == scenario.supplier.id
    assert len(request.items) == 3
    assert request.source_order_id is not None
    # 3 x 8.000 + 2 x 72.000 + 1 x 15.000
    assert request.total_price == Decimal("183000.00")
    assert request.currency == "CLP"


def test_total_is_the_sum_of_lots_times_stored_price(services, scenario):
    request = _create(services, scenario.supplier, [_item(scenario.small, 3), _item(scenario.large, 2)])

    by_offer = {i.lot_offer_id: i for i in request.items}
    assert by_offer[scenario.small.id].unit_price == Decimal("8000.00")
    assert by_offer[scenario.small.id].subtotal == Decimal("24000.00")
    assert by_offer[scenario.large.id].subtotal == Decimal("144000.00")
    assert request.total_price == sum(i.number_of_lots * i.unit_price for i in request.items)
    assert request.total_price == Decimal("168000.00")


def test_money_is_exact_decimal_not_float(services, scenario):
    """0.10 x 3 con float da 0.30000000000000004; con Decimal es exactamente 0.30."""
    cheap = services.catalog.create_offer(
        scenario.product.id, quantity=1, unit_of_measure="unidad", total_price="0.10", currency="CLP",
    )

    request = _create(services, scenario.supplier, [_item(cheap, 3)])

    assert request.total_price == Decimal("0.30")
    assert isinstance(request.total_price, Decimal)


def test_client_cannot_send_prices(services, scenario):
    # Por diseño, una línea solo tiene oferta y cantidad de lotes: no hay dónde poner un precio.
    with pytest.raises(TypeError):
        PurchaseItemInput(lot_offer_id=scenario.small.id, number_of_lots=1, unit_price="1")


def test_item_snapshot_captures_presentation_and_price(services, scenario):
    request = _create(services, scenario.supplier, [_item(scenario.small, 2)])

    item = request.items[0]
    assert item.lot_offer_id == scenario.small.id
    assert item.product_name == "Arroz grado 1"
    assert (item.lot_quantity, item.unit_of_measure) == (10, "bolsa")
    assert (item.unit_content, item.content_unit) == (Decimal("1.000"), "kg")
    assert item.number_of_lots == 2
    assert (item.unit_price, item.subtotal) == (Decimal("8000.00"), Decimal("16000.00"))


def test_historical_prices_survive_catalog_changes(services, scenario):
    request = _create(services, scenario.supplier, [_item(scenario.small, 2)])

    # El proveedor sube el precio, cambia la presentación y renombra el producto.
    services.catalog.update_offer(scenario.small.id, {"total_price": "9999", "quantity": 20, "unit_content": "2"})
    services.catalog.update_product(scenario.product.id, {"name": "Arroz premium"})
    services.catalog.deactivate_offer(scenario.small.id)

    reloaded = services.purchases.get_purchase_request(request.id)
    item = reloaded.items[0]
    assert (item.unit_price, item.subtotal, reloaded.total_price) == (
        Decimal("8000.00"), Decimal("16000.00"), Decimal("16000.00"))
    assert (item.lot_quantity, item.unit_content, item.product_name) == (10, Decimal("1.000"), "Arroz grado 1")
    assert item.lot_offer_id == scenario.small.id          # trazabilidad a la oferta original

    # Y una solicitud nueva usa el precio nuevo (la oferta debe estar activa).
    services.catalog.update_offer(scenario.small.id, {"is_active": True})
    assert _create(services, scenario.supplier, [_item(scenario.small)]).total_price == Decimal("9999.00")


# --------------------------------------------------------------- validaciones

def test_unknown_supplier_is_rejected(services, scenario):
    with pytest.raises(NotFoundError):
        services.purchases.create_purchase_request(
            supplier_id=uuid4(), delivery_address="x", contact_email="a@b.cl", items=[_item(scenario.small)])


def test_inactive_supplier_is_rejected(services, scenario):
    services.suppliers.deactivate_supplier(scenario.supplier.id)

    with pytest.raises(ConflictError):
        _create(services, scenario.supplier, [_item(scenario.small)])


def test_unknown_offer_is_rejected(services, scenario):
    ghost = PurchaseItemInput(lot_offer_id=uuid4(), number_of_lots=1)

    with pytest.raises(NotFoundError):
        _create(services, scenario.supplier, [_item(scenario.small), ghost])


def test_offer_of_another_supplier_is_rejected(services, scenario):
    other = services.suppliers.create_supplier(name="Distribuidora Norte", email="n@norte.cl")
    other_product = services.catalog.create_product(other.id, name="Arroz")
    foreign = services.catalog.create_offer(other_product.id, quantity=5, unit_of_measure="bolsa", total_price="4000")

    # Una solicitud va a UN proveedor: mezclar ofertas de otro se rechaza...
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [_item(scenario.small), _item(foreign)])
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [_item(foreign)])
    # ...y para comprar a ambos se crean solicitudes independientes.
    assert _create(services, other, [_item(foreign)]).supplier_id == other.id
    assert _create(services, scenario.supplier, [_item(scenario.small)]).supplier_id == scenario.supplier.id


def test_inactive_offer_is_rejected(services, scenario):
    services.catalog.deactivate_offer(scenario.small.id)

    with pytest.raises(ConflictError):
        _create(services, scenario.supplier, [_item(scenario.small)])


def test_offer_of_an_inactive_product_is_rejected(services, scenario):
    services.catalog.deactivate_product(scenario.product.id)

    with pytest.raises(ConflictError):
        _create(services, scenario.supplier, [_item(scenario.small)])


@pytest.mark.parametrize("lots", [0, -1, -100, 1.5, "2", None, True])
def test_number_of_lots_must_be_a_positive_integer(services, scenario, lots):
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [PurchaseItemInput(scenario.small.id, lots)])


def test_too_many_lots_is_rejected(services, scenario):
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [_item(scenario.small, 10_000_000)])


def test_items_are_required_and_bounded(services, scenario):
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [])
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [_item(scenario.small)] * (MAX_ITEMS + 1))


def test_duplicate_offer_in_one_request_is_rejected(services, scenario):
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [_item(scenario.small, 1), _item(scenario.small, 2)])


def test_invalid_offer_id_is_rejected(services, scenario):
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [PurchaseItemInput("no-es-uuid", 1)])


def test_all_offers_must_share_a_currency(services, scenario):
    usd = services.catalog.create_offer(
        scenario.product.id, quantity=1, unit_of_measure="caja", total_price="50", currency="USD")

    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [_item(scenario.small), _item(usd)])

    assert _create(services, scenario.supplier, [_item(usd, 2)]).currency == "USD"


@pytest.mark.parametrize("overrides", [
    {"delivery_address": ""},
    {"delivery_address": "x" * 301},
    {"contact_email": "malo"},
    {"contact_email": "a@b.cl\r\nBcc: x@y.cl"},
    {"source_order_id": "no-es-uuid"},
])
def test_invalid_request_data_is_rejected(services, scenario, overrides):
    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [_item(scenario.small)], **overrides)


def test_rejected_requests_leave_nothing_behind(services, scenario, db):
    other = services.suppliers.create_supplier(name="Otro", email="o@o.cl")
    foreign = services.catalog.create_offer(
        services.catalog.create_product(other.id, name="X").id, quantity=1, unit_of_measure="u", total_price="1")

    with pytest.raises(BusinessRuleViolation):
        _create(services, scenario.supplier, [_item(scenario.small), _item(foreign)])

    assert db.scalar(select(func.count()).select_from(PurchaseRequest)) == 0
    assert db.scalar(select(func.count()).select_from(PurchaseRequestItem)) == 0


def test_creation_is_transactional(services, scenario, session_factory):
    """Si falla al guardar una línea, no queda la cabecera huérfana: o todo o nada."""
    seen = []

    def explode(mapper, connection, target):
        seen.append(target)
        if len(seen) == 2:
            raise RuntimeError("fallo al insertar la segunda línea")

    event.listen(PurchaseRequestItem, "before_insert", explode)

    try:
        with pytest.raises(RuntimeError):
            _create(services, scenario.supplier, [_item(scenario.small), _item(scenario.large)])
    finally:
        event.remove(PurchaseRequestItem, "before_insert", explode)

    assert len(seen) == 2          # la primera línea SÍ se insertó antes del fallo...

    with session_factory() as fresh:   # ...y aun así no queda nada guardado
        assert fresh.scalar(select(func.count()).select_from(PurchaseRequest)) == 0
        assert fresh.scalar(select(func.count()).select_from(PurchaseRequestItem)) == 0


# ------------------------------------------------------------------ consulta

def test_get_and_list_requests(services, scenario):
    first = _draft(services, scenario)
    order_id = uuid4()
    second = _create(services, scenario.supplier, [_item(scenario.large)], source_order_id=order_id)

    assert services.purchases.get_purchase_request(first.id).id == first.id
    assert {r.id for r in services.purchases.list_purchase_requests()} == {first.id, second.id}
    assert [r.id for r in services.purchases.list_purchase_requests(source_order_id=order_id)] == [second.id]
    assert [r.id for r in services.purchases.list_purchase_requests(supplier_id=uuid4())] == []
    services.purchases.update_status(first.id, S.CANCELLED)
    assert [r.id for r in services.purchases.list_purchase_requests(status="CANCELLED")] == [first.id]
    with pytest.raises(BusinessRuleViolation):
        services.purchases.list_purchase_requests(status="NOPE")


def test_get_unknown_request_is_not_found(services):
    with pytest.raises(NotFoundError):
        services.purchases.get_purchase_request(uuid4())


# ------------------------------------------------------------------- estados

def test_the_transition_table_matches_the_documented_flow():
    assert ALLOWED_TRANSITIONS == {
        S.DRAFT: {S.PENDING_SEND, S.CANCELLED},
        S.PENDING_SEND: {S.SENT, S.FAILED, S.CANCELLED},
        S.SENT: {S.CONFIRMED, S.REJECTED, S.CANCELLED},
        S.FAILED: {S.PENDING_SEND, S.CANCELLED},
        S.CONFIRMED: set(),
        S.REJECTED: set(),
        S.CANCELLED: set(),
    }
    assert set(ALLOWED_TRANSITIONS) == set(S)


def _put_in_status(services, request, status):
    """Lleva una solicitud a `status` por caminos legítimos."""
    path = {
        S.DRAFT: [],
        S.PENDING_SEND: [S.PENDING_SEND],
        S.CANCELLED: [S.CANCELLED],
        S.SENT: "send",
        S.CONFIRMED: "send+" + S.CONFIRMED,
        S.REJECTED: "send+" + S.REJECTED,
    }[status]

    if isinstance(path, list):
        for step in path:
            services.purchases.update_status(request.id, step)
    else:
        services.purchases.send_purchase_request(request.id)
        if "+" in path:
            services.purchases.update_status(request.id, path.split("+")[1])

    return services.purchases.get_purchase_request(request.id)


@pytest.mark.parametrize("start,target", [
    (S.DRAFT, S.PENDING_SEND),
    (S.DRAFT, S.CANCELLED),
    (S.PENDING_SEND, S.CANCELLED),
    (S.SENT, S.CONFIRMED),
    (S.SENT, S.REJECTED),
    (S.SENT, S.CANCELLED),
])
def test_valid_manual_transitions(services, scenario, start, target):
    request = _put_in_status(services, _draft(services, scenario), start)

    assert services.purchases.update_status(request.id, target).status == target


@pytest.mark.parametrize("start,target", [
    (S.DRAFT, S.CONFIRMED),         # no se confirma lo que nunca se envió
    (S.DRAFT, S.REJECTED),
    (S.DRAFT, S.DRAFT),
    (S.PENDING_SEND, S.CONFIRMED),
    (S.PENDING_SEND, S.DRAFT),
    (S.SENT, S.DRAFT),
    (S.SENT, S.PENDING_SEND),
    (S.CONFIRMED, S.CANCELLED),     # los estados finales no tienen salida
    (S.CONFIRMED, S.REJECTED),
    (S.REJECTED, S.CONFIRMED),
    (S.CANCELLED, S.DRAFT),
    (S.CANCELLED, S.PENDING_SEND),
])
def test_invalid_transitions_are_rejected(services, scenario, start, target):
    request = _put_in_status(services, _draft(services, scenario), start)

    with pytest.raises(ConflictError):
        services.purchases.update_status(request.id, target)

    assert services.purchases.get_purchase_request(request.id).status == start     # sin cambios


@pytest.mark.parametrize("target", [S.SENT, S.FAILED])
def test_sent_and_failed_cannot_be_set_by_hand(services, scenario, target):
    """SENT/FAILED reflejan un envío real; fijarlos a mano permitiría fingirlo."""
    request = _put_in_status(services, _draft(services, scenario), S.PENDING_SEND)

    with pytest.raises(ConflictError):
        services.purchases.update_status(request.id, target)

    assert services.purchases.get_purchase_request(request.id).status == S.PENDING_SEND   # sin cambios


def test_unknown_status_value_is_rejected(services, scenario):
    with pytest.raises(BusinessRuleViolation):
        services.purchases.update_status(_draft(services, scenario).id, "ARCHIVED")


def test_update_status_of_unknown_request_is_not_found(services):
    with pytest.raises(NotFoundError):
        services.purchases.update_status(uuid4(), S.CANCELLED)


# --------------------------------------------------------------------- envío

def test_send_emails_the_supplier_and_marks_sent(services, scenario, notifier):
    request = _create(services, scenario.supplier, [_item(scenario.small, 3), _item(scenario.large, 2)])

    sent = services.purchases.send_purchase_request(request.id)

    assert sent.status == S.SENT                      # SENT, no CONFIRMED
    assert sent.sent_at is not None and sent.last_error is None
    assert len(notifier.sent) == 1
    message = notifier.sent[0]
    assert message.request_id == request.id
    assert message.supplier_name == "Mayorista Sur"
    assert message.supplier_email == "ventas@mayoristasur.cl"
    assert message.delivery_address == "Av. Los Carrera 1234, Concepción"
    assert message.contact_email == "compras@comunidad.cl"
    assert message.total_price == Decimal("168000.00") and message.currency == "CLP"
    assert {(l.number_of_lots, l.presentation, l.unit_price, l.subtotal) for l in message.lines} == {
        (3, "10 bolsa de 1 kg", Decimal("8000.00"), Decimal("24000.00")),
        (2, "100 bolsa de 1 kg", Decimal("72000.00"), Decimal("144000.00")),
    }


def test_send_does_not_happen_on_creation(services, scenario, notifier):
    _draft(services, scenario)

    assert notifier.sent == []        # solo se envía al invocar la operación


def test_send_is_idempotent_and_never_duplicates_the_email(services, scenario, notifier):
    request = _draft(services, scenario)

    first = services.purchases.send_purchase_request(request.id)
    second = services.purchases.send_purchase_request(request.id)       # reintento del cliente
    third = services.purchases.send_purchase_request(request.id)

    assert first.status == second.status == third.status == S.SENT
    assert len(notifier.sent) == 1
    assert second.sent_at == first.sent_at


def test_send_from_pending_send_works(services, scenario, notifier):
    request = _put_in_status(services, _draft(services, scenario), S.PENDING_SEND)

    assert services.purchases.send_purchase_request(request.id).status == S.SENT
    assert len(notifier.sent) == 1


def test_failed_send_marks_failed_records_the_reason_and_reports_it(services, scenario, notifier):
    notifier.error = ExternalServiceError("Could not send the purchase request email")
    request = _draft(services, scenario)

    with pytest.raises(ExternalServiceError):
        services.purchases.send_purchase_request(request.id)

    failed = services.purchases.get_purchase_request(request.id)
    assert failed.status == S.FAILED
    assert failed.sent_at is None
    assert failed.last_error == "Email delivery failed: ExternalServiceError"
    assert notifier.sent == []


def test_failure_reason_does_not_leak_internal_details(services, scenario, notifier):
    cause = ConnectionRefusedError("connect to smtp.internal.corp:25 refused, password=hunter2")
    error = ExternalServiceError("Could not send the purchase request email")
    error.__cause__ = cause
    notifier.error = error
    request = _draft(services, scenario)

    with pytest.raises(ExternalServiceError) as raised:
        services.purchases.send_purchase_request(request.id)

    stored = services.purchases.get_purchase_request(request.id).last_error
    assert stored == "Email delivery failed: ConnectionRefusedError"
    assert "hunter2" not in stored and "smtp.internal" not in stored
    assert "hunter2" not in raised.value.message


def test_an_unexpected_notifier_bug_also_ends_in_failed_not_in_a_stuck_state(services, scenario, notifier):
    notifier.error = RuntimeError("bug en el notificador")
    request = _draft(services, scenario)

    with pytest.raises(ExternalServiceError) as raised:
        services.purchases.send_purchase_request(request.id)

    assert "bug" not in raised.value.message                 # no se filtra la excepción interna
    assert services.purchases.get_purchase_request(request.id).status == S.FAILED


def test_failed_send_can_be_retried(services, scenario, notifier):
    notifier.error = ExternalServiceError("down")
    request = _draft(services, scenario)
    with pytest.raises(ExternalServiceError):
        services.purchases.send_purchase_request(request.id)

    notifier.error = None                                         # el SMTP vuelve
    retried = services.purchases.send_purchase_request(request.id)

    assert retried.status == S.SENT
    assert retried.last_error is None                             # limpia el error anterior
    assert len(notifier.sent) == 1


def test_a_second_failure_after_failed_stays_failed(services, scenario, notifier):
    notifier.error = ExternalServiceError("down")
    request = _draft(services, scenario)

    for _ in range(2):
        with pytest.raises(ExternalServiceError):
            services.purchases.send_purchase_request(request.id)

    assert services.purchases.get_purchase_request(request.id).status == S.FAILED


@pytest.mark.parametrize("final", [S.CANCELLED, S.CONFIRMED, S.REJECTED])
def test_requests_in_final_states_cannot_be_sent(services, scenario, notifier, final):
    request = _put_in_status(services, _draft(services, scenario), final)
    notifier.sent.clear()

    with pytest.raises(ConflictError):
        services.purchases.send_purchase_request(request.id)

    assert notifier.sent == []


def test_cannot_send_to_a_deactivated_supplier(services, scenario, notifier):
    request = _draft(services, scenario)
    services.suppliers.deactivate_supplier(scenario.supplier.id)

    with pytest.raises(ConflictError):
        services.purchases.send_purchase_request(request.id)

    assert notifier.sent == [] and services.purchases.get_purchase_request(request.id).status == S.DRAFT


def test_send_unknown_request_is_not_found(services):
    with pytest.raises(NotFoundError):
        services.purchases.send_purchase_request(uuid4())


def test_sent_is_not_confirmed(services, scenario):
    request = _draft(services, scenario)

    assert services.purchases.send_purchase_request(request.id).status != S.CONFIRMED
    assert services.purchases.update_status(request.id, S.CONFIRMED).status == S.CONFIRMED   # confirmación manual del proveedor


def test_send_uses_the_snapshot_not_the_current_catalog(services, scenario, notifier):
    request = _create(services, scenario.supplier, [_item(scenario.small, 2)])
    services.catalog.update_offer(scenario.small.id, {"total_price": "99999", "quantity": 7})

    services.purchases.send_purchase_request(request.id)

    line = notifier.sent[0].lines[0]
    assert (line.unit_price, line.lot_quantity, line.subtotal) == (Decimal("8000.00"), 10, Decimal("16000.00"))
