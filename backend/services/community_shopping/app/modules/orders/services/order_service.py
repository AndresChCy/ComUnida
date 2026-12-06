from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from app.modules.communities.public import CommunitiesPublic, CommunityRole
from app.modules.orders.models.order import (
    ALLOWED_TRANSITIONS,
    Order,
    OrderStatus,
)
from app.modules.orders.models.order_participant import (
    OrderParticipant,
    ParticipantStatus,
)
from app.modules.orders.repositories.order_repository import OrderRepository
from app.modules.orders.schemas.order import (
    OrderCreate,
    OrderStatusUpdate,
    ParticipantCreate,
)
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.shared.users_client import UsersClient


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    # Algunos motores (SQLite) devuelven fechas sin zona horaria.
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _is_open(order: Order) -> bool:
    """Un pedido acepta participantes si está OPEN y no venció su fecha límite."""
    if order.status != OrderStatus.OPEN:
        return False

    if order.closing_at is None:
        return True

    return _as_utc(order.closing_at) > _now()


class OrderService:
    def __init__(
        self,
        repository: OrderRepository,
        users: UsersClient,
        communities: CommunitiesPublic,
    ) -> None:
        self._repository = repository
        self._users = users
        self._communities = communities

    # ------------------------------------------------------------------ orders

    def create_order(self, data: OrderCreate) -> Order:
        if not self._users.is_active_user(data.created_by):
            raise NotFoundError("User not found")

        if not self._communities.community_exists(data.community_id):
            raise NotFoundError("Community not found")

        if not self._communities.is_member(data.created_by, data.community_id):
            raise PermissionDeniedError(
                "Only members of the community can create orders in it"
            )

        if data.closing_at is not None and data.closing_at <= _now():
            raise BusinessRuleViolation("closing_at must be in the future")

        order = Order(
            community_id=data.community_id,
            created_by=data.created_by,
            title=data.title,
            description=data.description,
            goal_amount=data.goal_amount,
            unit=data.unit,
            status=OrderStatus.OPEN,
            closing_at=data.closing_at,
        )

        return self._repository.add(order)

    def get_order(self, order_id: UUID) -> Order:
        order = self._repository.get_by_id(order_id)

        if order is None:
            raise NotFoundError("Order not found")

        return order

    def list_community_orders(self, community_id: UUID) -> list[Order]:
        if not self._communities.community_exists(community_id):
            raise NotFoundError("Community not found")

        return self._repository.list_by_community(community_id)

    def change_status(self, order_id: UUID, data: OrderStatusUpdate) -> Order:
        order = self.get_order(order_id)

        if not self._users.is_active_user(data.user_id):
            raise NotFoundError("User not found")

        if not self._can_manage(order, data.user_id):
            raise PermissionDeniedError(
                "Only the order creator or a community admin can change its status"
            )

        if data.status not in ALLOWED_TRANSITIONS[order.status]:
            raise ConflictError(
                f"Cannot change order status from {order.status} to {data.status}"
            )

        order.status = data.status

        return self._repository.save(order)

    # ------------------------------------------------------------ participants

    def join_order(self, order_id: UUID, data: ParticipantCreate) -> OrderParticipant:
        order = self.get_order(order_id)

        if not self._users.is_active_user(data.user_id):
            raise NotFoundError("User not found")

        if not self._communities.is_member(data.user_id, order.community_id):
            raise PermissionDeniedError(
                "Only members of the community can join its orders"
            )

        # Desde aquí se lee y escribe estado compartido del pedido: se bloquea su
        # fila para que dos participaciones simultáneas no superen la meta.
        order = self._repository.get_for_update(order_id)

        if order is None:
            raise NotFoundError("Order not found")

        if not _is_open(order):
            raise ConflictError("Order is closed")

        existing = self._repository.get_participant(order.id, data.user_id)

        if existing is not None and existing.status == ParticipantStatus.ACTIVE:
            raise ConflictError("User already participates in this order")

        # Solo cuentan los participantes ACTIVE: quien se retiró ya no reserva nada.
        committed = self._repository.sum_active_quantity(order.id)
        remaining = order.goal_amount - committed

        if data.quantity > remaining:
            raise ConflictError(
                f"Quantity exceeds the remaining amount of the order "
                f"({remaining} {order.unit} left)"
            )

        if existing is not None:
            # Quien se retiró y vuelve a participar reutiliza su fila (hay una
            # sola por usuario y pedido, por la restricción única).
            existing.quantity = data.quantity
            existing.status = ParticipantStatus.ACTIVE
            existing.joined_at = _now()

            return self._repository.update_participant(existing)

        participant = OrderParticipant(
            order_id=order.id,
            user_id=data.user_id,
            quantity=data.quantity,
            status=ParticipantStatus.ACTIVE,
        )

        try:
            return self._repository.add_participant(participant)
        except IntegrityError as exc:
            # Dos solicitudes simultáneas: gana la restricción única.
            raise ConflictError("User already participates in this order") from exc

    def leave_order(self, order_id: UUID, user_id: UUID) -> OrderParticipant:
        """Retira a un participante: pasa a WITHDRAWN y libera su cantidad."""
        order = self.get_order(order_id)

        participant = self._repository.get_participant(order.id, user_id)

        if participant is None:
            raise NotFoundError("User does not participate in this order")

        if participant.status != ParticipantStatus.ACTIVE:
            raise ConflictError("User already withdrew from this order")

        if not _is_open(order):
            raise ConflictError("Order is closed: participation can no longer be withdrawn")

        participant.status = ParticipantStatus.WITHDRAWN

        return self._repository.update_participant(participant)

    def list_participants(self, order_id: UUID) -> list[OrderParticipant]:
        order = self.get_order(order_id)

        return self._repository.list_participants(order.id)

    # ----------------------------------------------------------------- helpers

    def _can_manage(self, order: Order, user_id: UUID) -> bool:
        if order.created_by == user_id:
            return True

        return self._communities.has_role(
            user_id, order.community_id, CommunityRole.ADMIN
        )
