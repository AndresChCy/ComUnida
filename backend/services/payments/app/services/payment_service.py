import logging
from datetime import datetime, timezone
from urllib.parse import urlencode
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from app.models.payment import Payment, PaymentStatus
from app.orders_client import OrdersClient
from app.repositories.payment_repository import PaymentRepository
from app.schemas.payment import PaymentCreate, PaymentStartResponse
from app.shared.exceptions import (
    ConflictError,
    OrdersServiceUnavailableError,
    PaymentGatewayError,
)
from app.transbank import TransbankClient, TransbankError

logger = logging.getLogger(__name__)


class PaymentService:
    def __init__(
        self,
        repository: PaymentRepository,
        orders: OrdersClient,
        transbank: TransbankClient,
        return_url: str,
        frontend_url: str,
        commerce_code: str,
    ) -> None:
        self._repository = repository
        self._orders = orders
        self._transbank = transbank
        self._return_url = return_url
        self._frontend_url = frontend_url
        self._commerce_code = commerce_code

    def start(self, data: PaymentCreate) -> PaymentStartResponse:
        """Inicia el pago de lo que le falta pagar a una persona en un pedido.

        Orders valida, bloquea el pedido y aparta las unidades; luego se crea la
        transacción en Transbank. La persona termina de pagar en su sitio.
        """
        intent = self._orders.prepare_payment(data.order_id, data.user_id)

        # Un intento anterior sin completar ya no sirve: solo hay uno en curso.
        self._repository.abandon_open(intent.participant_id)

        # buy_order admite hasta 26 caracteres.
        buy_order = f"CU{uuid4().hex[:24]}"

        try:
            transaction = self._transbank.create(
                buy_order, str(intent.user_id), intent.amount, self._return_url
            )
        except TransbankError as exc:
            raise PaymentGatewayError("Could not start the payment with Transbank") from exc

        payment = Payment(
            participant_id=intent.participant_id,
            order_id=intent.order_id,
            user_id=intent.user_id,
            buy_order=buy_order,
            session_id=str(intent.user_id),
            amount=intent.amount,
            status=PaymentStatus.CREATED,
            token=transaction.token,
            commerce_code=self._commerce_code,
        )

        try:
            payment = self._repository.add(payment)
        except IntegrityError as exc:
            raise ConflictError("There is already a payment in progress") from exc

        # La URL de Transbank no se guarda: el cliente la necesita solo ahora.
        return PaymentStartResponse(
            id=payment.id,
            order_id=payment.order_id,
            amount=payment.amount,
            status=payment.status,
            token=transaction.token,
            url=transaction.url,
        )

    def handle_return(self, params: dict[str, str]) -> str:
        """Procesa el regreso desde Transbank y devuelve a dónde redirigir.

        Transbank vuelve con `token_ws` (la persona pagó o fue rechazada),
        `TBK_TOKEN` (anuló el pago en su sitio) o solo `TBK_ORDEN_COMPRA` (el
        tiempo para pagar se agotó). Es idempotente: repetir el retorno de un
        pago ya resuelto no lo confirma de nuevo.
        """
        token = params.get("token_ws")

        if token:
            return self._finish(token, params)

        aborted = params.get("TBK_TOKEN")

        if aborted:
            payment = self._repository.get_by_token(aborted, for_update=True)

            return self._close_unpaid(payment, "cancelado")

        buy_order = params.get("TBK_ORDEN_COMPRA")

        if buy_order:
            return self._close_unpaid(self._repository.get_by_buy_order(buy_order), "expirado")

        return self._redirect("error", None)

    # ---------------------------------------------------------------- helpers

    def _finish(self, token: str, params: dict[str, str]) -> str:
        payment = self._repository.get_by_token(token, for_update=True)

        if payment is None:
            return self._redirect("error", None)

        if payment.status != PaymentStatus.CREATED:
            # Ya resuelto: no se confirma de nuevo. Si community_shopping no
            # alcanzó a enterarse, se reintenta informarle (idempotente).
            if payment.settled_at is None:
                self._settle(payment, payment.status == PaymentStatus.CAPTURED)

            state = "aprobado" if payment.status == PaymentStatus.CAPTURED else "rechazado"

            return self._redirect(state, payment)

        try:
            result = self._transbank.commit(token)
        except TransbankError as exc:
            payment.status = PaymentStatus.FAILED
            payment.raw_response = {"error": str(exc)}
            self._repository.save(payment)
            self._settle(payment, False)

            return self._redirect("error", payment)

        approved = result.approved and result.amount == payment.amount

        payment.status = PaymentStatus.CAPTURED if approved else PaymentStatus.FAILED
        payment.response_code = result.response_code
        payment.authorization_code = result.authorization_code
        payment.raw_response = result.raw
        self._repository.save(payment)

        self._settle(payment, approved)

        return self._redirect("aprobado" if approved else "rechazado", payment)

    def _settle(self, payment: Payment, approved: bool) -> None:
        """Informa el resultado a community_shopping sin perder el pago si falla.

        El pago ya está resuelto aquí (y cobrado, si fue aprobado): si
        community_shopping no responde, `settled_at` queda en NULL y se
        reintenta cuando la persona vuelva a pasar por /payments/return.
        """
        try:
            self._orders.settle_payment(
                payment.order_id, payment.user_id, payment.amount, approved
            )
        except OrdersServiceUnavailableError:
            logger.exception(
                "Payment %s (%s) resolved but the orders service was not notified",
                payment.id,
                payment.status,
            )
            return

        payment.settled_at = datetime.now(timezone.utc)
        self._repository.save(payment)

    def _close_unpaid(self, payment: Payment | None, state: str) -> str:
        if payment is None:
            return self._redirect("error", None)

        if payment.status == PaymentStatus.CREATED:
            payment.status = PaymentStatus.FAILED
            self._repository.save(payment)
            self._settle(payment, False)

        return self._redirect(state, payment)

    def _redirect(self, state: str, payment: Payment | None) -> str:
        query = {"pago": state}

        if payment is not None:
            query["pedido"] = str(payment.order_id)

        return f"{self._frontend_url}/?{urlencode(query)}"
