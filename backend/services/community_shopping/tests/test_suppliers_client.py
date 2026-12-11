"""RemoteSuppliersClient: traducción de mensajes y errores gRPC, autenticación y configuración.

Se prueba con un canal simulado (sin red): lo que se verifica es lo que el cliente
ENVÍA (mensajes, token, timeout) y cómo TRADUCE lo que recibe.
"""

import dataclasses
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import grpc
import jwt
import pytest
from google.protobuf.timestamp_pb2 import Timestamp

from app.proto import suppliers_pb2 as pb
from app.shared.config import get_settings
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    PendingFeatureError,
)
from app.shared.suppliers_client import (
    ACTIVE_PURCHASE_STATUSES,
    SUPPLIERS_SCOPES,
    RemoteSuppliersClient,
    SuppliersClient,
)

KEY = "una-clave-de-prueba-de-al-menos-32-caracteres!!"


class RpcFailure(grpc.RpcError):
    def __init__(self, code, details=""):
        super().__init__(details)
        self._code, self._details = code, details

    def code(self):
        return self._code

    def details(self):
        return self._details


class FakeChannel:
    """Canal simulado: `handlers` mapea 'Servicio/Método' -> función(request) -> respuesta."""

    def __init__(self, **handlers):
        self.handlers = handlers
        self.calls = []                                        # (método, request, timeout, metadata)

    def unary_unary(self, path, request_serializer, response_deserializer, **_):
        method = path.strip("/").rsplit(".", 1)[-1]            # 'CatalogService/GetProduct'

        def call(request, timeout=None, metadata=None, **_):
            self.calls.append((method, request, timeout, metadata))
            result = self.handlers[method](request)

            if isinstance(result, Exception):
                raise result

            return result

        return call


def _settings(**overrides):
    base = dataclasses.replace(
        get_settings(),
        suppliers_jwt_key=KEY, suppliers_jwt_algorithm="HS256", suppliers_jwt_audience="suppliers",
        suppliers_jwt_issuer=None, suppliers_timeout_seconds=3.0, service_name="community_shopping",
        suppliers_token_ttl_seconds=60,
    )

    return dataclasses.replace(base, **overrides)


def _client(channel=None, **settings):
    return RemoteSuppliersClient(_settings(**settings), channel=channel)


def _ts(year=2026, month=12, day=5):
    stamp = Timestamp()
    stamp.FromDatetime(datetime(year, month, day, 15, 0, tzinfo=timezone.utc))

    return stamp


def _product_message(product_id=None):
    return pb.CatalogProduct(
        id=str(product_id or uuid4()), name="Arroz grado 1", category="Granos", brand="Tucapel", is_active=True,
        supplier=pb.SupplierRef(id=str(uuid4()), name="Mayorista Sur", is_active=True),
        offers=[
            pb.LotOffer(id=str(uuid4()), product_id="x", quantity=10, unit_of_measure="bolsa", unit_content="1.000",
                        content_unit="kg", total_price="8000.00", currency="CLP", is_active=True),
            pb.LotOffer(id=str(uuid4()), product_id="x", quantity=1, unit_of_measure="caja", total_price="500.00",
                        currency="CLP", is_active=True),
        ],
        created_at=_ts(), updated_at=_ts(),
    )


def _purchase_message(request_id=None, order_id=None, status=pb.PURCHASE_REQUEST_STATUS_DRAFT, sent=False):
    message = pb.PurchaseRequest(
        id=str(request_id or uuid4()), supplier_id=str(uuid4()), delivery_address="Av. 1", contact_email="a@b.cl",
        status=status, total_price="24000.00", currency="CLP", created_at=_ts(), updated_at=_ts(),
        items=[pb.PurchaseRequestItem(id="i", lot_offer_id=str(uuid4()), product_name="Arroz", lot_quantity=10,
                                      unit_of_measure="bolsa", unit_content="1.000", content_unit="kg",
                                      number_of_lots=3, unit_price="8000.00", subtotal="24000.00")],
    )

    if order_id:
        message.source_order_id = str(order_id)

    if sent:
        message.sent_at.CopyFrom(_ts())
        message.last_error = "x"

    return message


# ------------------------------------------------------------- mapeo de datos

def test_get_product_maps_the_message_including_optional_fields():
    message = _product_message()
    channel = FakeChannel(**{"CatalogService/GetProduct": lambda request: message})

    product = _client(channel).get_product(uuid4())

    assert (product.name, product.brand, product.category, product.description) == ("Arroz grado 1", "Tucapel", "Granos", None)
    assert (product.supplier.name, str(product.supplier_id)) == ("Mayorista Sur", message.supplier.id)
    first, second = product.offers
    assert (first.quantity, first.unit_content, first.content_unit, first.total_price) == (10, Decimal("1.000"), "kg", Decimal("8000.00"))
    assert (second.unit_content, second.content_unit) == (None, None)            # opcionales ausentes -> None
    assert isinstance(first.total_price, Decimal)                                  # nunca float


def test_get_product_returns_none_when_it_does_not_exist_or_is_unavailable():
    channel = FakeChannel(**{"CatalogService/GetProduct": lambda r: RpcFailure(grpc.StatusCode.NOT_FOUND, "Product not found")})

    assert _client(channel).get_product(uuid4()) is None


def test_list_catalog_sends_only_the_filters_given():
    channel = FakeChannel(**{"CatalogService/ListCatalog": lambda r: pb.ListCatalogResponse(products=[_product_message()])})
    supplier_id = uuid4()

    products = _client(channel).list_catalog(supplier_id=supplier_id, name="arroz", limit=20, offset=40)

    request = channel.calls[0][1]
    assert len(products) == 1
    assert (request.supplier_id, request.name, request.limit, request.offset) == (str(supplier_id), "arroz", 20, 40)
    assert not request.HasField("category")


def test_create_purchase_request_sends_ids_and_lots_but_never_a_price():
    order_id, supplier_id, offer_id = uuid4(), uuid4(), uuid4()
    channel = FakeChannel(**{"PurchaseService/CreatePurchaseRequest": lambda r: _purchase_message(order_id=order_id)})

    info = _client(channel).create_purchase_request(
        supplier_id=supplier_id, source_order_id=order_id, delivery_address="Av. 1",
        contact_email="a@b.cl", items=[(offer_id, 3)],
    )

    request = channel.calls[0][1]
    assert request.supplier_id == str(supplier_id) and request.source_order_id == str(order_id)
    assert [(i.lot_offer_id, i.number_of_lots) for i in request.items] == [(str(offer_id), 3)]
    assert {f.name for f in pb.PurchaseItemInput.DESCRIPTOR.fields} == {"lot_offer_id", "number_of_lots"}   # sin precio
    assert info.source_order_id == order_id and info.status == "DRAFT"
    assert info.total_price == Decimal("24000.00")
    assert (info.items[0].unit_price, info.items[0].subtotal) == (Decimal("8000.00"), Decimal("24000.00"))


def test_purchase_status_and_optional_timestamps_are_mapped():
    sent = _purchase_message(status=pb.PURCHASE_REQUEST_STATUS_SENT, sent=True)
    channel = FakeChannel(**{"PurchaseService/GetPurchaseRequest": lambda r: sent})

    info = _client(channel).get_purchase_request(uuid4())

    assert info.status == "SENT"
    assert info.sent_at == datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)
    assert info.last_error == "x" and info.source_order_id is None


def test_list_purchase_requests_filters_by_source_order():
    order_id = uuid4()
    channel = FakeChannel(**{"PurchaseService/ListPurchaseRequests": lambda r: pb.ListPurchaseRequestsResponse(
        purchase_requests=[_purchase_message(order_id=order_id)])})

    [info] = _client(channel).list_purchase_requests(source_order_id=order_id)

    assert channel.calls[0][1].source_order_id == str(order_id)
    assert info.source_order_id == order_id


def test_active_statuses_free_the_order_only_when_cancelled_or_rejected():
    assert ACTIVE_PURCHASE_STATUSES == {"DRAFT", "PENDING_SEND", "SENT", "CONFIRMED", "FAILED"}
    assert not {"CANCELLED", "REJECTED"} & ACTIVE_PURCHASE_STATUSES


# ---------------------------------------------------------- autenticación

def test_every_call_carries_a_fresh_short_lived_service_token_and_a_timeout():
    channel = FakeChannel(**{"CatalogService/GetProduct": lambda r: _product_message()})
    _client(channel).get_product(uuid4())

    _, _, timeout, metadata = channel.calls[0]
    assert timeout == 3.0
    (key, value), = metadata
    assert key == "authorization" and value.startswith("Bearer ")
    claims = jwt.decode(value.removeprefix("Bearer "), KEY, algorithms=["HS256"], audience="suppliers")
    assert claims["sub"] == "community_shopping"
    assert set(claims["scope"].split()) == set(SUPPLIERS_SCOPES)
    assert claims["exp"] - claims["iat"] == 60


def test_the_service_never_asks_for_write_access_to_the_catalog():
    assert "catalog:write" not in SUPPLIERS_SCOPES
    assert set(SUPPLIERS_SCOPES) == {"catalog:read", "purchases:read", "purchases:write", "purchases:send"}


def test_issuer_and_audience_come_from_the_settings():
    channel = FakeChannel(**{"CatalogService/GetProduct": lambda r: _product_message()})
    _client(channel, suppliers_jwt_issuer="cs", suppliers_jwt_audience="suppliers-prod").get_product(uuid4())

    token = channel.calls[0][3][0][1].removeprefix("Bearer ")
    claims = jwt.decode(token, KEY, algorithms=["HS256"], audience="suppliers-prod")
    assert claims["iss"] == "cs"


# ------------------------------------------------------ traducción de errores

@pytest.mark.parametrize("code,expected", [
    (grpc.StatusCode.NOT_FOUND, NotFoundError),
    (grpc.StatusCode.INVALID_ARGUMENT, BusinessRuleViolation),
    (grpc.StatusCode.FAILED_PRECONDITION, ConflictError),
    (grpc.StatusCode.UNAVAILABLE, ExternalServiceError),
    (grpc.StatusCode.DEADLINE_EXCEEDED, ExternalServiceError),
    (grpc.StatusCode.INTERNAL, ExternalServiceError),
])
def test_grpc_status_codes_become_domain_errors(code, expected):
    channel = FakeChannel(**{"PurchaseService/GetPurchaseRequest": lambda r: RpcFailure(code, "detalle de Suppliers")})

    with pytest.raises(expected):
        _client(channel).get_purchase_request(uuid4())


def test_business_errors_keep_suppliers_message_for_the_user():
    channel = FakeChannel(**{"PurchaseService/CreatePurchaseRequest": lambda r: RpcFailure(
        grpc.StatusCode.FAILED_PRECONDITION, "Lot offer is not active: abc")})

    with pytest.raises(ConflictError, match="Lot offer is not active"):
        _client(channel).create_purchase_request(
            supplier_id=uuid4(), source_order_id=uuid4(), delivery_address="x", contact_email="a@b.cl", items=[(uuid4(), 1)])


@pytest.mark.parametrize("code", [grpc.StatusCode.UNAUTHENTICATED, grpc.StatusCode.PERMISSION_DENIED])
def test_credential_problems_are_a_service_error_not_a_user_error_and_leak_nothing(code, caplog):
    channel = FakeChannel(**{"CatalogService/GetProduct": lambda r: RpcFailure(code, "Missing permission: catalog:read")})

    with caplog.at_level("ERROR"):
        with pytest.raises(ExternalServiceError) as raised:
            _client(channel).get_product(uuid4())

    assert raised.value.message == "The suppliers service is not available"
    assert "catalog:read" not in raised.value.message
    assert "Missing permission" in caplog.text                      # el detalle queda solo en el log


def test_transport_errors_do_not_leak_internal_addresses():
    channel = FakeChannel(**{"CatalogService/ListCatalog": lambda r: RpcFailure(
        grpc.StatusCode.UNAVAILABLE, "failed to connect to all addresses; ipv4:172.18.0.5:50051")})

    with pytest.raises(ExternalServiceError) as raised:
        _client(channel).list_catalog()

    assert "172.18" not in raised.value.message


def test_a_failed_send_has_its_own_actionable_message():
    channel = FakeChannel(**{"PurchaseService/SendPurchaseRequest": lambda r: RpcFailure(
        grpc.StatusCode.UNAVAILABLE, "Could not send the purchase request email")})

    with pytest.raises(ExternalServiceError, match="try again later"):
        _client(channel).send_purchase_request(uuid4())


# ------------------------------------------------------------ configuración

def test_without_a_signing_key_every_operation_is_501_and_nothing_connects():
    channel = FakeChannel()                                        # sin handlers: cualquier llamada fallaría
    client = _client(channel, suppliers_jwt_key=None)

    for operation in (
        lambda: client.get_product(uuid4()),
        lambda: client.list_catalog(),
        lambda: client.list_purchase_requests(source_order_id=uuid4()),
        lambda: client.send_purchase_request(uuid4()),
    ):
        with pytest.raises(PendingFeatureError, match="SUPPLIERS_JWT_KEY"):
            operation()

    assert channel.calls == []


def test_constructing_the_client_does_not_open_a_channel_or_need_generated_code():
    client = RemoteSuppliersClient(_settings())             # no lanza: la conexión es perezosa

    assert isinstance(client, SuppliersClient)
