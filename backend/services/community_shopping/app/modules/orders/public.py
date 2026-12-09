"""Interfaz pública del módulo Orders.

Es lo único de Orders que otros módulos (Payments) pueden importar. Delega
siempre en el service del módulo (nunca en sus repositories) y entrega datos
simples, no modelos de base de datos.
"""

from dataclasses import dataclass
from uuid import UUID

from app.modules.orders.services.order_service import OrderService

__all__ = ["OrdersPublic", "PaymentIntent"]


@dataclass(frozen=True)
class PaymentIntent:
    """Lo que hay que cobrarle a una persona ahora, en pesos enteros."""

    participant_id: UUID
    order_id: UUID
    user_id: UUID
    amount: int


class OrdersPublic:
    def __init__(self, service: OrderService) -> None:
        self._service = service

    def prepare_payment(self, order_id: UUID, user_id: UUID) -> PaymentIntent:
        """Valida que la persona pueda pagar, aparta sus unidades y devuelve el monto.

        Lanza NotFoundError, PermissionDeniedError o ConflictError (pedido
        cerrado, reserva vencida, nada que pagar) según el caso.
        """
        participant, amount = self._service.prepare_payment(order_id, user_id)

        return PaymentIntent(
            participant_id=participant.id,
            order_id=participant.order_id,
            user_id=participant.user_id,
            amount=amount,
        )

    def settle_payment(self, order_id: UUID, user_id: UUID, amount: int, approved: bool) -> None:
        """Registra en la participación el resultado del pago (aprobado o no)."""
        self._service.settle_payment(order_id, user_id, amount, approved)
