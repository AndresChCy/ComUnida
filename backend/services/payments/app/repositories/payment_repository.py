from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.payment import Payment, PaymentStatus


class PaymentRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, payment: Payment) -> Payment:
        self._db.add(payment)

        try:
            self._db.commit()
        except IntegrityError:
            self._db.rollback()
            raise

        self._db.refresh(payment)

        return payment

    def save(self, payment: Payment) -> Payment:
        self._db.add(payment)
        self._db.commit()
        self._db.refresh(payment)

        return payment

    def get_by_token(self, token: str, for_update: bool = False) -> Payment | None:
        statement = select(Payment).where(Payment.token == token)

        if for_update:
            # Dos retornos simultáneos del mismo pago no deben confirmarse dos veces.
            statement = statement.with_for_update().execution_options(populate_existing=True)

        return self._db.scalar(statement)

    def get_by_buy_order(self, buy_order: str) -> Payment | None:
        return self._db.scalar(select(Payment).where(Payment.buy_order == buy_order))

    def abandon_open(self, participant_id: UUID) -> None:
        """Marca como fallido el pago en curso de una participación (si lo hay).

        Se usa al iniciar un pago nuevo: el intento anterior que nunca se
        completó ya no sirve, y solo puede haber uno en curso a la vez. No hay
        nada que informar a community_shopping, por eso queda como informado.
        """
        self._db.execute(
            update(Payment)
            .where(
                Payment.participant_id == participant_id,
                Payment.status == PaymentStatus.CREATED,
            )
            .values(status=PaymentStatus.FAILED, settled_at=func.now())
        )
        self._db.commit()
