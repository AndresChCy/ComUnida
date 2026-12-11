from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.orders.models.order import Order, OrderStatus
from app.modules.orders.models.order_participant import (
    OrderParticipant,
    ParticipantPaymentStatus,
    ParticipantStatus,
)


class OrderRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, order_id: UUID) -> Order | None:
        return self._db.get(Order, order_id)

    def get_for_update(self, order_id: UUID) -> Order | None:
        """Lee el pedido bloqueando su fila hasta el próximo commit/rollback.

        Serializa las participaciones concurrentes de un mismo pedido para que
        la suma de cantidades no supere la meta (en PostgreSQL: FOR UPDATE).
        """
        statement = (
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return self._db.scalar(statement)

    def list_by_community(self, community_id: UUID) -> list[Order]:
        statement = (
            select(Order)
            .where(Order.community_id == community_id)
            .order_by(Order.created_at.desc())
        )

        return list(self._db.scalars(statement))

    def add(self, order: Order) -> Order:
        return self.save(order)

    def save(self, order: Order) -> Order:
        self._db.add(order)
        self._db.commit()
        self._db.refresh(order)

        return order

    def get_participant(
        self,
        order_id: UUID,
        user_id: UUID
    ) -> OrderParticipant | None:
        return self._db.scalar(
            select(OrderParticipant).where(
                OrderParticipant.order_id == order_id,
                OrderParticipant.user_id == user_id
            )
        )

    def sum_active_quantity(self, order_id: UUID, now: datetime) -> Decimal:
        """Suma las unidades tomadas (ocupadas) en el pedido.

        Cuentan los participantes ACTIVE con pago capturado/autorizado y los que aún no
        pagan pero tienen la reserva vigente (o sin vencimiento).
        Debe coincidir con `OrderService._holds_units`.
        """
        holds_units = or_(
            OrderParticipant.payment_status.in_(
                (ParticipantPaymentStatus.AUTHORIZED, ParticipantPaymentStatus.CAPTURED)
            ),
            and_(
                OrderParticipant.payment_status == ParticipantPaymentStatus.PENDING,
                or_(
                    OrderParticipant.reserved_until.is_(None),
                    OrderParticipant.reserved_until > now,
                ),
            ),
        )

        total = self._db.scalar(
            select(func.coalesce(func.sum(OrderParticipant.quantity), 0)).where(
                OrderParticipant.order_id == order_id,
                OrderParticipant.status == ParticipantStatus.ACTIVE,
                holds_units,
            )
        )

        return Decimal(str(total))

    def list_participants(self, order_id: UUID) -> list[OrderParticipant]:
        statement = (
            select(OrderParticipant)
            .where(OrderParticipant.order_id == order_id)
            .order_by(OrderParticipant.joined_at)
        )

        return list(self._db.scalars(statement))

    def update_participant(self, participant: OrderParticipant) -> OrderParticipant:
        self._db.add(participant)
        self._db.commit()
        self._db.refresh(participant)

        return participant

    def add_participant(self, participant: OrderParticipant) -> OrderParticipant:
        self._db.add(participant)

        try:
            self._db.commit()
        except IntegrityError:
            self._db.rollback()
            raise

        self._db.refresh(participant)

        return participant

    # --- Supresión de datos de un usuario (Ley 21.719) -----------------------

    def erase_user(self, user_id: UUID, erased_user_id: UUID) -> dict[str, int]:
        """Desvincula al usuario de pedidos y participaciones. Idempotente; hace commit.

        * Participaciones: pasan a un seudónimo aleatorio propio de cada fila (la restricción
          única pedido+usuario se respeta y las filas no quedan vinculables entre sí). Si el
          pedido sigue ABIERTO, además se retira (WITHDRAWN) y su cantidad vuelve a quedar
          disponible; en pedidos ya cerrados se conserva el registro anonimizado porque los
          demás participantes dependen de él.
        * Pedidos creados por el usuario: el creador pasa a `erased_user_id`.
        """
        rows = self._db.execute(
            select(OrderParticipant, Order.status)
            .join(Order, Order.id == OrderParticipant.order_id)
            .where(OrderParticipant.user_id == user_id)
        ).all()

        withdrawn = 0
        for participant, order_status in rows:
            if order_status == OrderStatus.OPEN and participant.status == ParticipantStatus.ACTIVE:
                participant.status = ParticipantStatus.WITHDRAWN
                withdrawn += 1
            participant.user_id = uuid4()

        orders = self._db.query(Order).filter(Order.created_by == user_id).update(
            {Order.created_by: erased_user_id}, synchronize_session=False
        )

        self._db.commit()

        return {
            "participations_anonymized": len(rows),
            "participations_withdrawn": withdrawn,
            "orders_unlinked": orders,
        }
