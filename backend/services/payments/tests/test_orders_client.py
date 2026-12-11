"""Cliente HTTP hacia community_shopping (con transporte simulado)."""

import json
from uuid import uuid4

import httpx
import pytest

from app.orders_client import HttpOrdersClient
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    NotFoundError,
    OrdersServiceUnavailableError,
    PendingFeatureError,
    PermissionDeniedError,
)


def _client(handler) -> HttpOrdersClient:
    return HttpOrdersClient(
        "http://orders.test/", "secreto", transport=httpx.MockTransport(handler)
    )


def test_prepare_payment_calls_the_internal_api_with_the_token():
    order_id, user_id, participant_id = uuid4(), uuid4(), uuid4()
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["token"] = request.headers["X-Internal-Token"]
        seen["body"] = json.loads(request.content)

        return httpx.Response(200, json={
            "participant_id": str(participant_id),
            "order_id": str(order_id),
            "user_id": str(user_id),
            "amount": 16500,
        })

    intent = _client(handler).prepare_payment(order_id, user_id)

    assert seen["url"] == f"http://orders.test/internal/v1/orders/{order_id}/payments/prepare"
    assert seen["token"] == "secreto"
    assert seen["body"] == {"user_id": str(user_id)}
    assert (intent.participant_id, intent.order_id, intent.user_id, intent.amount) == (
        participant_id, order_id, user_id, 16500
    )


def test_settle_payment_sends_the_result():
    order_id, user_id = uuid4(), uuid4()
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)

        return httpx.Response(204)

    _client(handler).settle_payment(order_id, user_id, 16500, True)

    assert seen["url"].endswith(f"/internal/v1/orders/{order_id}/payments/settle")
    assert seen["body"] == {"user_id": str(user_id), "amount": 16500, "approved": True}


@pytest.mark.parametrize(
    "status, error",
    [
        (403, PermissionDeniedError),
        (404, NotFoundError),
        (409, ConflictError),
        (422, BusinessRuleViolation),
        (501, PendingFeatureError),
    ],
)
def test_orders_business_errors_keep_their_meaning_and_message(status, error):
    client = _client(lambda request: httpx.Response(status, json={"detail": "mensaje"}))

    with pytest.raises(error) as raised:
        client.prepare_payment(uuid4(), uuid4())

    assert raised.value.message == "mensaje"


@pytest.mark.parametrize("status", [401, 500, 503])
def test_unexpected_statuses_mean_the_orders_service_is_unavailable(status):
    client = _client(lambda request: httpx.Response(status, json={"detail": "x"}))

    with pytest.raises(OrdersServiceUnavailableError):
        client.settle_payment(uuid4(), uuid4(), 100, True)


def test_network_errors_and_garbage_responses_mean_unavailable():
    def down(request):
        raise httpx.ConnectError("boom")

    with pytest.raises(OrdersServiceUnavailableError):
        _client(down).prepare_payment(uuid4(), uuid4())

    with pytest.raises(OrdersServiceUnavailableError):
        _client(lambda request: httpx.Response(200, content=b"no es json")).prepare_payment(uuid4(), uuid4())

    with pytest.raises(OrdersServiceUnavailableError):
        _client(lambda request: httpx.Response(200, json={"amount": 1})).prepare_payment(uuid4(), uuid4())
