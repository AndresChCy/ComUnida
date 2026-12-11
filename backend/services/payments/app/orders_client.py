"""Puerto hacia el microservicio community_shopping (pedidos y participaciones).

Payments no conoce la base de datos de pedidos: le pide a community_shopping,
por su API interna (`/internal/v1/...`), que valide y aparte las unidades antes
de cobrar (`prepare_payment`) y le informa el resultado del cobro
(`settle_payment`). Las llamadas llevan el secreto compartido en
`X-Internal-Token`. En las pruebas se sustituye por un cliente en memoria.
"""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import httpx

from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    NotFoundError,
    OrdersServiceUnavailableError,
    PendingFeatureError,
    PermissionDeniedError,
)

# Errores de community_shopping que se propagan tal cual a quien llama.
_ERRORS_BY_STATUS = {
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    422: BusinessRuleViolation,
    501: PendingFeatureError,
}


@dataclass(frozen=True)
class PaymentIntent:
    """Lo que hay que cobrarle a una persona ahora, en pesos enteros."""

    participant_id: UUID
    order_id: UUID
    user_id: UUID
    amount: int


class OrdersClient(Protocol):
    def prepare_payment(self, order_id: UUID, user_id: UUID) -> PaymentIntent:
        """Valida que la persona pueda pagar, aparta sus unidades y devuelve el monto.

        Lanza NotFoundError, PermissionDeniedError, ConflictError o
        BusinessRuleViolation según el caso, y OrdersServiceUnavailableError
        si community_shopping no responde.
        """
        ...

    def settle_payment(
        self, order_id: UUID, user_id: UUID, amount: int, approved: bool
    ) -> None:
        """Informa a community_shopping el resultado del pago (aprobado o no)."""
        ...


class HttpOrdersClient:
    def __init__(
        self,
        base_url: str,
        internal_token: str,
        timeout: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"X-Internal-Token": internal_token},
            timeout=timeout,
            transport=transport,
        )

    def prepare_payment(self, order_id: UUID, user_id: UUID) -> PaymentIntent:
        data = self._post(
            f"/internal/v1/orders/{order_id}/payments/prepare",
            {"user_id": str(user_id)},
        )

        try:
            return PaymentIntent(
                participant_id=UUID(data["participant_id"]),
                order_id=UUID(data["order_id"]),
                user_id=UUID(data["user_id"]),
                amount=int(data["amount"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise OrdersServiceUnavailableError(
                "Unexpected response from the orders service"
            ) from exc

    def settle_payment(
        self, order_id: UUID, user_id: UUID, amount: int, approved: bool
    ) -> None:
        self._post(
            f"/internal/v1/orders/{order_id}/payments/settle",
            {"user_id": str(user_id), "amount": amount, "approved": approved},
        )

    def _post(self, path: str, body: dict) -> dict:
        try:
            response = self._client.post(path, json=body)
        except httpx.HTTPError as exc:
            raise OrdersServiceUnavailableError("Could not reach the orders service") from exc

        if response.is_success:
            if not response.content:  # 204 No Content (settle)
                return {}

            try:
                return response.json()
            except ValueError as exc:
                raise OrdersServiceUnavailableError(
                    "Unexpected response from the orders service"
                ) from exc

        error = _ERRORS_BY_STATUS.get(response.status_code)

        if error is None:
            raise OrdersServiceUnavailableError(
                f"The orders service answered HTTP {response.status_code}"
            )

        try:
            message = str(response.json().get("detail", ""))
        except (ValueError, AttributeError):
            message = ""

        raise error(message)
