"""Operaciones gRPC: se invocan los servicers directamente (sin red).

Verifican el comportamiento extremo a extremo de la interfaz gRPC —mensajes,
conversión de decimales/fechas, códigos de estado— sobre la misma lógica y base
de datos que usa REST. Las pruebas con un servidor `grpc.aio` real y
serialización de red están en `test_grpc_server.py`.
"""

import asyncio
from decimal import Decimal

import grpc
import pytest

from tests.conftest import Aborted, FakeContext

C = grpc.StatusCode


def call(method, request):
    """Invoca un método del servicer y devuelve la respuesta."""
    return asyncio.run(method(request, FakeContext()))


def fail(method, request):
    """Invoca un método que debe ser rechazado; devuelve (código, detalle)."""
    with pytest.raises(Aborted) as raised:
        asyncio.run(method(request, FakeContext()))

    return raised.value.code, raised.value.details


# ------------------------------------------------------------------- helpers

def _supplier(s, pb, **kw):
    data = dict(name="Mayorista Sur", email="ventas@mayoristasur.cl")
    data.update(kw)

    return call(s.suppliers.CreateSupplier, pb.CreateSupplierRequest(**data))


def _product(s, pb, supplier_id, **kw):
    data = dict(supplier_id=supplier_id, name="Arroz grado 1", brand="Tucapel", category="Granos")
    data.update(kw)

    return call(s.catalog.CreateProduct, pb.CreateProductRequest(**data))


def _offer(s, pb, product_id, **kw):
    data = dict(product_id=product_id, quantity=10, unit_of_measure="bolsa",
                unit_content="1", content_unit="kg", total_price="8000")
    data.update(kw)

    return call(s.catalog.CreateLotOffer, pb.CreateLotOfferRequest(**data))


@pytest.fixture()
def world(servicers, pb):
    """Proveedor + producto + dos lotes (10 x $8.000 y 100 x $72.000), vía gRPC."""
    from types import SimpleNamespace

    supplier = _supplier(servicers, pb)
    product = _product(servicers, pb, supplier.id)

    return SimpleNamespace(
        supplier=supplier,
        product=product,
        small=_offer(servicers, pb, product.id, quantity=10, total_price="8000"),
        large=_offer(servicers, pb, product.id, quantity=100, total_price="72000"),
    )


def _purchase(s, pb, world, lots=((("small", 3)), ("large", 2)), **kw):
    items = [pb.PurchaseItemInput(lot_offer_id=getattr(world, name).id, number_of_lots=n) for name, n in lots]
    data = dict(supplier_id=world.supplier.id, delivery_address="Av. Los Carrera 1234",
                contact_email="compras@comunidad.cl", items=items)
    data.update(kw)

    return call(s.purchases.CreatePurchaseRequest, pb.CreatePurchaseRequestRequest(**data))


# --------------------------------------------------------------- proveedores

def test_supplier_lifecycle(servicers, pb):
    created = _supplier(servicers, pb, rut="76.123.456-7", phone="123")

    assert created.id and created.name == "Mayorista Sur" and created.is_active is True
    assert created.rut == "76.123.456-7" and created.HasField("rut")
    assert not created.HasField("address")                         # opcional ausente
    assert created.created_at.seconds > 0                          # Timestamp real

    fetched = call(servicers.suppliers.GetSupplier, pb.GetSupplierRequest(id=created.id))
    assert fetched.id == created.id

    updated = call(servicers.suppliers.UpdateSupplier, pb.UpdateSupplierRequest(id=created.id, name="Sur SpA", phone=""))
    assert updated.name == "Sur SpA"
    assert not updated.HasField("phone")                           # "" borra el valor
    assert updated.rut == "76.123.456-7"                           # no enviado -> intacto
    assert updated.email == "ventas@mayoristasur.cl"

    deactivated = call(servicers.suppliers.DeactivateSupplier, pb.DeactivateSupplierRequest(id=created.id))
    assert deactivated.is_active is False
    assert call(servicers.suppliers.GetSupplier, pb.GetSupplierRequest(id=created.id)).name == "Sur SpA"


def test_list_suppliers_filters_and_paginates(servicers, pb):
    first = _supplier(servicers, pb, name="Alfa")
    second = _supplier(servicers, pb, name="Bravo")
    call(servicers.suppliers.DeactivateSupplier, pb.DeactivateSupplierRequest(id=second.id))

    active = call(servicers.suppliers.ListSuppliers, pb.ListSuppliersRequest())
    everything = call(servicers.suppliers.ListSuppliers, pb.ListSuppliersRequest(include_inactive=True))
    paged = call(servicers.suppliers.ListSuppliers, pb.ListSuppliersRequest(include_inactive=True, limit=1, offset=1))

    assert [s.id for s in active.suppliers] == [first.id]
    assert [s.name for s in everything.suppliers] == ["Alfa", "Bravo"]
    assert [s.name for s in paged.suppliers] == ["Bravo"]


# ------------------------------------------------------------------ catálogo

def test_product_and_independent_offers(servicers, pb, world):
    product = call(servicers.catalog.GetProduct, pb.GetProductRequest(id=world.product.id))

    assert product.supplier.id == world.supplier.id and product.supplier.name == "Mayorista Sur"
    assert [(o.quantity, o.total_price, o.unit_content, o.content_unit, o.currency) for o in product.offers] == [
        (10, "8000.00", "1.000", "kg", "CLP"),
        (100, "72000.00", "1.000", "kg", "CLP"),
    ]


def test_money_travels_as_decimal_strings_never_floats(servicers, pb, world):
    cheap = _offer(servicers, pb, world.product.id, quantity=1, unit_of_measure="u", total_price="0.10",
                   unit_content="0.5", content_unit="L")
    assert cheap.total_price == "0.10" and cheap.unit_content == "0.500"

    request = _purchase(servicers, pb, SimpleWorld(world.supplier, cheap=cheap), lots=(("cheap", 3),))

    assert request.total_price == "0.30"           # con float sería 0.30000000000000004
    assert isinstance(request.total_price, str)


class SimpleWorld:
    def __init__(self, supplier, **offers):
        self.supplier = supplier
        for name, offer in offers.items():
            setattr(self, name, offer)


def test_the_proto_has_no_way_to_send_a_price_in_a_purchase_item(pb):
    with pytest.raises(ValueError):
        pb.PurchaseItemInput(lot_offer_id="x", number_of_lots=1, unit_price="1")
    with pytest.raises(ValueError):
        pb.CreatePurchaseRequestRequest(total_price="1")


def test_list_catalog_filters(servicers, pb, world):
    other = _supplier(servicers, pb, name="Norte")
    oil = _product(servicers, pb, other.id, name="Aceite", brand="Chef", category="Aceites")
    _offer(servicers, pb, oil.id, quantity=12, unit_of_measure="botella")

    everything = call(servicers.catalog.ListCatalog, pb.ListCatalogRequest())
    by_supplier = call(servicers.catalog.ListCatalog, pb.ListCatalogRequest(supplier_id=other.id))
    by_name = call(servicers.catalog.ListCatalog, pb.ListCatalogRequest(name="ARROZ", category="granos"))

    assert {p.supplier.name for p in everything.products} == {"Mayorista Sur", "Norte"}
    assert [p.name for p in by_supplier.products] == ["Aceite"]
    assert [p.id for p in by_name.products] == [world.product.id]


def test_update_and_deactivate_offer(servicers, pb, world):
    updated = call(servicers.catalog.UpdateLotOffer,
                   pb.UpdateLotOfferRequest(id=world.small.id, total_price="8500", quantity=12))
    assert (updated.total_price, updated.quantity) == ("8500.00", 12)

    cleared = call(servicers.catalog.UpdateLotOffer,
                   pb.UpdateLotOfferRequest(id=world.small.id, unit_content="", content_unit=""))
    assert not cleared.HasField("unit_content") and not cleared.HasField("content_unit")

    off = call(servicers.catalog.DeactivateLotOffer, pb.DeactivateLotOfferRequest(id=world.small.id))
    assert off.is_active is False
    visible = call(servicers.catalog.GetProduct, pb.GetProductRequest(id=world.product.id))
    assert [o.id for o in visible.offers] == [world.large.id]
    everything = call(servicers.catalog.GetProduct, pb.GetProductRequest(id=world.product.id, include_inactive=True))
    assert len(everything.offers) == 2


def test_update_product_can_deactivate_it(servicers, pb, world):
    product = call(servicers.catalog.UpdateProduct, pb.UpdateProductRequest(id=world.product.id, is_active=False))

    assert product.is_active is False
    assert fail(servicers.catalog.GetProduct, pb.GetProductRequest(id=world.product.id))[0] == C.NOT_FOUND


# ---------------------------------------------------------------- solicitudes

def test_create_purchase_request_computes_the_total_on_the_server(servicers, pb, world):
    request = _purchase(servicers, pb, world)

    assert request.status == pb.PURCHASE_REQUEST_STATUS_DRAFT
    assert request.total_price == "168000.00"                      # 3 x 8.000 + 2 x 72.000
    assert request.currency == "CLP" and request.supplier_id == world.supplier.id
    by_offer = {i.lot_offer_id: i for i in request.items}
    assert (by_offer[world.small.id].unit_price, by_offer[world.small.id].subtotal) == ("8000.00", "24000.00")
    assert (by_offer[world.large.id].number_of_lots, by_offer[world.large.id].subtotal) == (2, "144000.00")
    assert not request.HasField("sent_at") and not request.HasField("source_order_id")


def test_purchase_keeps_snapshots_when_the_catalog_changes(servicers, pb, world):
    request = _purchase(servicers, pb, world, lots=(("small", 2),))

    call(servicers.catalog.UpdateLotOffer, pb.UpdateLotOfferRequest(id=world.small.id, total_price="9999", quantity=20))
    call(servicers.catalog.DeactivateLotOffer, pb.DeactivateLotOfferRequest(id=world.small.id))

    item = call(servicers.purchases.GetPurchaseRequest, pb.GetPurchaseRequestRequest(id=request.id)).items[0]
    assert (item.unit_price, item.lot_quantity, item.subtotal) == ("8000.00", 10, "16000.00")


def test_source_order_id_is_kept(servicers, pb, world):
    order_id = "11111111-2222-3333-4444-555555555555"
    request = _purchase(servicers, pb, world, lots=(("small", 1),), source_order_id=order_id)

    assert request.source_order_id == order_id
    found = call(servicers.purchases.ListPurchaseRequests, pb.ListPurchaseRequestsRequest(source_order_id=order_id))
    assert [r.id for r in found.purchase_requests] == [request.id]


def test_list_purchase_requests_by_status(servicers, pb, world):
    keep = _purchase(servicers, pb, world, lots=(("small", 1),))
    drop = _purchase(servicers, pb, world, lots=(("small", 1),))
    call(servicers.purchases.UpdatePurchaseStatus,
         pb.UpdatePurchaseStatusRequest(id=drop.id, status=pb.PURCHASE_REQUEST_STATUS_CANCELLED))

    drafts = call(servicers.purchases.ListPurchaseRequests,
                  pb.ListPurchaseRequestsRequest(status=pb.PURCHASE_REQUEST_STATUS_DRAFT))
    cancelled = call(servicers.purchases.ListPurchaseRequests,
                     pb.ListPurchaseRequestsRequest(status=pb.PURCHASE_REQUEST_STATUS_CANCELLED))

    assert [r.id for r in drafts.purchase_requests] == [keep.id]
    assert [r.id for r in cancelled.purchase_requests] == [drop.id]


def test_send_emails_once_and_is_idempotent(servicers, pb, world, notifier):
    request = _purchase(servicers, pb, world)

    sent = call(servicers.purchases.SendPurchaseRequest, pb.SendPurchaseRequestRequest(id=request.id))
    again = call(servicers.purchases.SendPurchaseRequest, pb.SendPurchaseRequestRequest(id=request.id))

    assert sent.status == again.status == pb.PURCHASE_REQUEST_STATUS_SENT      # SENT, no CONFIRMED
    assert sent.HasField("sent_at") and not sent.HasField("last_error")
    assert len(notifier.sent) == 1
    assert notifier.sent[0].supplier_email == "ventas@mayoristasur.cl"
    assert notifier.sent[0].total_price == Decimal("168000.00")


def test_failed_send_is_unavailable_marks_failed_and_can_be_retried(servicers, pb, world, notifier):
    from app.shared.exceptions import ExternalServiceError

    request = _purchase(servicers, pb, world)
    notifier.error = ExternalServiceError("Could not send the purchase request email")

    code, details = fail(servicers.purchases.SendPurchaseRequest, pb.SendPurchaseRequestRequest(id=request.id))

    assert code == C.UNAVAILABLE and details == "Could not send the purchase request email"
    failed = call(servicers.purchases.GetPurchaseRequest, pb.GetPurchaseRequestRequest(id=request.id))
    assert failed.status == pb.PURCHASE_REQUEST_STATUS_FAILED
    assert failed.last_error == "Email delivery failed: ExternalServiceError"

    notifier.error = None
    retried = call(servicers.purchases.SendPurchaseRequest, pb.SendPurchaseRequestRequest(id=request.id))
    assert retried.status == pb.PURCHASE_REQUEST_STATUS_SENT and not retried.HasField("last_error")
    assert len(notifier.sent) == 1


def test_status_transitions(servicers, pb, world):
    request = _purchase(servicers, pb, world)
    S = pb

    def update(status):
        return servicers.purchases.UpdatePurchaseStatus, pb.UpdatePurchaseStatusRequest(id=request.id, status=status)

    assert fail(*update(S.PURCHASE_REQUEST_STATUS_CONFIRMED))[0] == C.FAILED_PRECONDITION   # DRAFT -> CONFIRMED
    assert fail(*update(S.PURCHASE_REQUEST_STATUS_SENT))[0] == C.FAILED_PRECONDITION        # solo lo fija el envío
    assert fail(*update(S.PURCHASE_REQUEST_STATUS_FAILED))[0] == C.FAILED_PRECONDITION
    assert call(*update(S.PURCHASE_REQUEST_STATUS_PENDING_SEND)).status == S.PURCHASE_REQUEST_STATUS_PENDING_SEND
    call(servicers.purchases.SendPurchaseRequest, pb.SendPurchaseRequestRequest(id=request.id))
    assert call(*update(S.PURCHASE_REQUEST_STATUS_CONFIRMED)).status == S.PURCHASE_REQUEST_STATUS_CONFIRMED
    assert fail(*update(S.PURCHASE_REQUEST_STATUS_CANCELLED))[0] == C.FAILED_PRECONDITION   # CONFIRMED es final


# ------------------------------------------------------------ códigos de error

@pytest.mark.parametrize("build,expected", [
    # NOT_FOUND
    (lambda s, pb, w: (s.suppliers.GetSupplier, pb.GetSupplierRequest(id="00000000-0000-0000-0000-000000000001")), C.NOT_FOUND),
    (lambda s, pb, w: (s.catalog.GetProduct, pb.GetProductRequest(id="00000000-0000-0000-0000-000000000001")), C.NOT_FOUND),
    (lambda s, pb, w: (s.catalog.CreateLotOffer, pb.CreateLotOfferRequest(
        product_id="00000000-0000-0000-0000-000000000001", quantity=1, unit_of_measure="u", total_price="1")), C.NOT_FOUND),
    (lambda s, pb, w: (s.purchases.GetPurchaseRequest, pb.GetPurchaseRequestRequest(id="00000000-0000-0000-0000-000000000001")), C.NOT_FOUND),
    (lambda s, pb, w: (s.purchases.SendPurchaseRequest, pb.SendPurchaseRequestRequest(id="00000000-0000-0000-0000-000000000001")), C.NOT_FOUND),
    # INVALID_ARGUMENT
    (lambda s, pb, w: (s.suppliers.GetSupplier, pb.GetSupplierRequest(id="no-es-uuid")), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.suppliers.CreateSupplier, pb.CreateSupplierRequest(name="", email="a@b.cl")), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.suppliers.CreateSupplier, pb.CreateSupplierRequest(name="X", email="malo")), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.suppliers.UpdateSupplier, pb.UpdateSupplierRequest(id=w.supplier.id)), C.INVALID_ARGUMENT),   # nada que actualizar
    (lambda s, pb, w: (s.catalog.CreateLotOffer, pb.CreateLotOfferRequest(
        product_id=w.product.id, quantity=0, unit_of_measure="u", total_price="1")), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.catalog.CreateLotOffer, pb.CreateLotOfferRequest(
        product_id=w.product.id, quantity=1, unit_of_measure="u", total_price="-5")), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.catalog.CreateLotOffer, pb.CreateLotOfferRequest(
        product_id=w.product.id, quantity=1, unit_of_measure="u", total_price="1.999")), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.catalog.CreateLotOffer, pb.CreateLotOfferRequest(
        product_id=w.product.id, quantity=1, unit_of_measure="u", total_price="abc")), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.purchases.CreatePurchaseRequest, pb.CreatePurchaseRequestRequest(
        supplier_id=w.supplier.id, delivery_address="x", contact_email="a@b.cl")), C.INVALID_ARGUMENT),         # sin ítems
    (lambda s, pb, w: (s.purchases.CreatePurchaseRequest, pb.CreatePurchaseRequestRequest(
        supplier_id=w.supplier.id, delivery_address="x", contact_email="a@b.cl",
        items=[pb.PurchaseItemInput(lot_offer_id=w.small.id, number_of_lots=0)])), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.purchases.CreatePurchaseRequest, pb.CreatePurchaseRequestRequest(
        supplier_id=w.supplier.id, delivery_address="x", contact_email="a@b.cl",
        items=[pb.PurchaseItemInput(lot_offer_id=w.small.id, number_of_lots=-3)])), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.purchases.UpdatePurchaseStatus, pb.UpdatePurchaseStatusRequest(id="00000000-0000-0000-0000-000000000001")), C.INVALID_ARGUMENT),  # status sin especificar
    (lambda s, pb, w: (s.purchases.UpdatePurchaseStatus, pb.UpdatePurchaseStatusRequest(id="00000000-0000-0000-0000-000000000001", status=99)), C.INVALID_ARGUMENT),
    (lambda s, pb, w: (s.suppliers.ListSuppliers, pb.ListSuppliersRequest(limit=501)), C.INVALID_ARGUMENT),
])
def test_grpc_status_codes(servicers, pb, world, build, expected):
    method, request = build(servicers, pb, world)

    assert fail(method, request)[0] == expected


def test_business_conflicts_are_failed_precondition(servicers, pb, world):
    call(servicers.catalog.DeactivateLotOffer, pb.DeactivateLotOfferRequest(id=world.small.id))
    inactive_offer = pb.CreatePurchaseRequestRequest(
        supplier_id=world.supplier.id, delivery_address="x", contact_email="a@b.cl",
        items=[pb.PurchaseItemInput(lot_offer_id=world.small.id, number_of_lots=1)])
    assert fail(servicers.purchases.CreatePurchaseRequest, inactive_offer)[0] == C.FAILED_PRECONDITION

    call(servicers.suppliers.DeactivateSupplier, pb.DeactivateSupplierRequest(id=world.supplier.id))
    inactive_supplier = pb.CreatePurchaseRequestRequest(
        supplier_id=world.supplier.id, delivery_address="x", contact_email="a@b.cl",
        items=[pb.PurchaseItemInput(lot_offer_id=world.large.id, number_of_lots=1)])
    assert fail(servicers.purchases.CreatePurchaseRequest, inactive_supplier)[0] == C.FAILED_PRECONDITION


def test_offer_of_another_supplier_is_invalid_argument(servicers, pb, world):
    other = _supplier(servicers, pb, name="Norte")
    foreign = _offer(servicers, pb, _product(servicers, pb, other.id).id)

    code, _ = fail(servicers.purchases.CreatePurchaseRequest, pb.CreatePurchaseRequestRequest(
        supplier_id=world.supplier.id, delivery_address="x", contact_email="a@b.cl",
        items=[pb.PurchaseItemInput(lot_offer_id=foreign.id, number_of_lots=1)]))

    assert code == C.INVALID_ARGUMENT


def test_unexpected_errors_never_leak_internal_details(servicers, pb, monkeypatch, caplog):
    async def boom(operation):
        raise RuntimeError("password=hunter2 host=db.internal")

    monkeypatch.setattr(servicers.suppliers._provider, "run", boom)

    code, details = fail(servicers.suppliers.GetSupplier, pb.GetSupplierRequest(id="00000000-0000-0000-0000-000000000001"))

    assert code == C.INTERNAL and details == "Internal server error"
    assert "hunter2" not in details
    assert "hunter2" in caplog.text              # el detalle queda solo en el log del servidor
