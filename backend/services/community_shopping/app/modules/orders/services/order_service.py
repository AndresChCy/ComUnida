from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from app.modules.catalog.public import CatalogPublic, ProductInfo
from app.modules.communities.public import CommunitiesPublic, CommunityRole
from app.modules.orders.models.order import (
    ALLOWED_TRANSITIONS,
    Order,
    OrderStatus,
    UnitOfMeasure,
)
from app.modules.orders.models.order_participant import (
    OrderParticipant,
    ParticipantPaymentStatus,
    ParticipantStatus,
)
from app.modules.orders.pricing import LinePricing, amount_due, price_line
from app.modules.orders.repositories.order_repository import OrderRepository
from app.modules.orders.schemas.order import (
    OrderCreate,
    OrderItemCreate,
    OrderStatusUpdate,
    ParticipantAdd,
    ParticipantCreate,
    QuoteItemResponse,
    QuoteRequest,
    QuoteResponse,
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


def _quantity_text(value: Decimal) -> str:
    return str(int(value)) if value == value.to_integral_value() else format(value.normalize(), "f")


def _merge_lines(base: list[dict] | None, extra: list[dict] | None) -> list[dict]:
    """Suma dos listas de líneas {product_id, quantity} por producto."""
    totals: dict[str, Decimal] = {}

    for line in [*(base or []), *(extra or [])]:
        totals[line["product_id"]] = totals.get(line["product_id"], Decimal("0")) + Decimal(
            str(line["quantity"])
        )

    return [
        {"product_id": product_id, "quantity": _quantity_text(quantity)}
        for product_id, quantity in totals.items()
    ]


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
        catalog: CatalogPublic,
        shipping_rate_bps: int = 1000,
        reservation_minutes: int = 0,
        order_duration_days: int = 7,
        payment_hold_minutes: int = 10,
    ) -> None:
        self._repository = repository
        self._users = users
        self._communities = communities
        self._catalog = catalog
        self._shipping_rate_bps = shipping_rate_bps
        self._reservation_minutes = reservation_minutes
        self._order_duration_days = order_duration_days
        self._payment_hold_minutes = max(payment_hold_minutes, 1)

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

        priced = bool(data.items) and data.items[0].is_priced
        items = self._prepare_items(data.items)

        # Un pedido con precio dura como máximo lo que dura la autorización del
        # pago; si no se indica fecha límite, se usa esa duración.
        closing_at = data.closing_at

        if priced:
            latest = _now() + timedelta(days=self._order_duration_days)

            if closing_at is None:
                closing_at = latest
            elif closing_at > latest:
                raise BusinessRuleViolation(
                    f"closing_at cannot be more than {self._order_duration_days} days away"
                )

        order = Order(
            community_id=data.community_id,
            created_by=data.created_by,
            title=data.title,
            description=data.description,
            goal_amount=Decimal(str(items[0]["goal_amount"])) if items else data.goal_amount,
            unit=UnitOfMeasure(items[0]["unit"]) if items else data.unit,
            items=items,
            shipping_rate_bps=self._shipping_rate_bps if priced else None,
            status=OrderStatus.OPEN,
            closing_at=closing_at,
        )

        return self._repository.add(order)

    def quote(self, data: QuoteRequest) -> QuoteResponse:
        """Calcula cuánto costaría un pedido, sin crearlo.

        Usa exactamente el mismo cálculo que `create_order`, así que lo que se
        muestra antes de publicar coincide con lo que se guarda.
        """
        lines = []

        for item in data.items:
            product, pricing = self._price_product(item.product_id, item.lots, item.lot_id)
            lines.append(
                QuoteItemResponse(
                    product_id=product.id,
                    product_name=product.name,
                    lot_id=product.lot_id,
                    content_amount=product.content_amount,
                    content_unit=product.content_unit,
                    unit=UnitOfMeasure(product.unit),
                    lots=pricing.lots,
                    lot_units=pricing.lot_units,
                    lot_price=pricing.lot_price,
                    total_units=pricing.total_units,
                    subtotal=pricing.subtotal,
                    shipping_amount=pricing.shipping_amount,
                    total=pricing.total,
                    unit_price=pricing.unit_price,
                )
            )

        return QuoteResponse(
            shipping_rate_bps=self._shipping_rate_bps,
            items=lines,
            subtotal=sum(line.subtotal for line in lines),
            shipping_amount=sum(line.shipping_amount for line in lines),
            total=sum(line.total for line in lines),
        )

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

        now = _now()
        existing = self._repository.get_participant(order.id, data.user_id)

        # Una reserva vencida o un pago fallido ya no ocupan unidades: la
        # persona puede volver a intentarlo reutilizando su fila.
        if existing is not None and self._holds_units(existing, now):
            raise ConflictError("User already participates in this order")

        priced = False
        amount: int | None = None

        # Pedidos con varios productos: validar la meta independientemente por product_id.
        item_quantities = [item.model_dump(mode="json") for item in data.items]
        if order.items:
            if not item_quantities:
                raise BusinessRuleViolation("This order requires quantities for its products")
            goals = {item["product_id"]: Decimal(str(item["goal_amount"])) for item in order.items}
            unit_prices = {item["product_id"]: item.get("unit_price") for item in order.items}
            selected = {item["product_id"]: Decimal(str(item["quantity"])) for item in item_quantities}
            if set(selected) - set(goals):
                raise BusinessRuleViolation("Participation contains a product not included in the order")
            priced = all(price is not None for price in unit_prices.values())
            if priced and any(quantity != quantity.to_integral_value() for quantity in selected.values()):
                raise BusinessRuleViolation("Products with a price are sold in whole units")
            active_participants = self._repository.list_participants(order.id)
            for product_id, quantity in selected.items():
                committed = sum(
                    Decimal(str(line["quantity"]))
                    for participant in active_participants
                    for line in self._held_lines(participant, now)
                    if line["product_id"] == product_id
                )
                if committed + quantity > goals[product_id]:
                    raise ConflictError(f"Quantity exceeds the remaining amount for product {product_id}")
            aggregate_quantity = sum(selected.values(), Decimal("0"))
            if priced:
                amount = amount_due(
                    {product_id: int(quantity) for product_id, quantity in selected.items()},
                    unit_prices,
                )
        else:
            committed = self._repository.sum_active_quantity(order.id, now)
            remaining = order.goal_amount - committed
            if data.quantity is None or data.quantity > remaining:
                raise ConflictError(
                    f"Quantity exceeds the remaining amount of the order ({remaining} {order.unit} left)"
                )
            aggregate_quantity = data.quantity

        # Con precio, las unidades quedan reservadas hasta `reserved_until`
        # mientras la persona paga (0 minutos = sin vencimiento).
        reserved_until = (
            now + timedelta(minutes=self._reservation_minutes)
            if priced and self._reservation_minutes > 0
            else None
        )

        if existing is not None:
            # Quien se retiró y vuelve a participar reutiliza su fila (hay una
            # sola por usuario y pedido, por la restricción única).
            existing.quantity = aggregate_quantity
            existing.item_quantities = item_quantities
            existing.status = ParticipantStatus.ACTIVE
            existing.payment_status = ParticipantPaymentStatus.PENDING
            existing.amount_due = amount
            existing.amount_paid = 0
            existing.pending_items = None
            existing.pending_amount = None
            existing.reserved_until = reserved_until
            existing.joined_at = now

            return self._repository.update_participant(existing)

        participant = OrderParticipant(
            order_id=order.id,
            user_id=data.user_id,
            quantity=aggregate_quantity,
            item_quantities=item_quantities,
            status=ParticipantStatus.ACTIVE,
            payment_status=ParticipantPaymentStatus.PENDING,
            amount_due=amount,
            reserved_until=reserved_until,
        )

        try:
            return self._repository.add_participant(participant)
        except IntegrityError as exc:
            # Dos solicitudes simultáneas: gana la restricción única.
            raise ConflictError("User already participates in this order") from exc

    def add_to_participation(
        self, order_id: UUID, user_id: UUID, data: ParticipantAdd
    ) -> OrderParticipant:
        """Suma unidades a la participación activa de una persona.

        Evita tener que retirarse y volver a unirse. Las unidades nuevas se
        suman a las que ya tenía, se validan contra lo que queda del pedido y el
        monto a pagar se recalcula sobre el total. Solo mientras no haya pagado.
        """
        order = self.get_order(order_id)

        if not self._users.is_active_user(user_id):
            raise NotFoundError("User not found")

        if not self._communities.is_member(user_id, order.community_id):
            raise PermissionDeniedError(
                "Only members of the community can change their participation"
            )

        order = self._repository.get_for_update(order_id)

        if order is None:
            raise NotFoundError("Order not found")

        if not _is_open(order):
            raise ConflictError("Order is closed")

        now = _now()
        participant = self._repository.get_participant(order.id, user_id)

        if participant is None:
            raise NotFoundError("Participation not found")

        if not self._holds_units(participant, now):
            raise ConflictError("Participation is not active: join the order again")

        paid = participant.payment_status in (
            ParticipantPaymentStatus.AUTHORIZED,
            ParticipantPaymentStatus.CAPTURED,
        )

        if paid and not order.items:
            raise ConflictError("Participation is already paid and cannot be changed")

        if not order.items:
            committed = self._repository.sum_active_quantity(order.id, now)
            remaining = order.goal_amount - committed

            if data.quantity is None or data.quantity > remaining:
                raise ConflictError(
                    f"Quantity exceeds the remaining amount of the order ({remaining} {order.unit} left)"
                )

            participant.quantity = participant.quantity + data.quantity

            return self._repository.update_participant(participant)

        goals = {item["product_id"]: Decimal(str(item["goal_amount"])) for item in order.items}
        unit_prices = {item["product_id"]: item.get("unit_price") for item in order.items}
        added = {item.product_id: Decimal(str(item.quantity)) for item in data.items}

        if not added:
            raise BusinessRuleViolation("This order requires quantities for its products")

        if set(added) - set(goals):
            raise BusinessRuleViolation("Addition contains a product not included in the order")

        priced = all(price is not None for price in unit_prices.values())

        if priced and any(quantity != quantity.to_integral_value() for quantity in added.values()):
            raise BusinessRuleViolation("Products with a price are sold in whole units")

        holders = self._repository.list_participants(order.id)

        for product_id, quantity in added.items():
            committed = sum(
                Decimal(str(line["quantity"]))
                for holder in holders
                for line in self._held_lines(holder, now)
                if line["product_id"] == product_id
            )

            if committed + quantity > goals[product_id]:
                raise ConflictError(f"Quantity exceeds the remaining amount for product {product_id}")

        if paid:
            # Quien ya pagó no cambia lo pagado: las unidades nuevas quedan
            # apartadas unos minutos y se suman cuando se apruebe un segundo
            # pago solo por la diferencia.
            if not priced:
                raise ConflictError("Participation is already paid and cannot be changed")

            pending = _merge_lines(
                participant.pending_items if self._pending_valid(participant, now) else None,
                [{"product_id": pid, "quantity": _quantity_text(q)} for pid, q in added.items()],
            )
            participant.pending_items = pending
            participant.pending_amount = amount_due(
                {line["product_id"]: int(Decimal(line["quantity"])) for line in pending},
                unit_prices,
            )
            participant.reserved_until = now + timedelta(minutes=self._payment_hold_minutes)

            return self._repository.update_participant(participant)

        participant.item_quantities = _merge_lines(
            participant.item_quantities,
            [{"product_id": pid, "quantity": _quantity_text(q)} for pid, q in added.items()],
        )
        totals = {
            line["product_id"]: Decimal(str(line["quantity"]))
            for line in participant.item_quantities
        }
        participant.quantity = sum(totals.values(), Decimal("0"))

        if priced:
            participant.amount_due = amount_due(
                {product_id: int(quantity) for product_id, quantity in totals.items()},
                unit_prices,
            )

            if self._reservation_minutes > 0:
                participant.reserved_until = now + timedelta(minutes=self._reservation_minutes)

        return self._repository.update_participant(participant)

    # ---------------------------------------------------------------- payments

    def prepare_payment(self, order_id: UUID, user_id: UUID) -> tuple[OrderParticipant, int]:
        """Valida que la persona pueda pagar y devuelve cuánto debe pagar ahora.

        Bloquea el pedido (si otra persona lo está modificando, espera su turno)
        y aparta las unidades unos minutos desde este momento. El monto es lo
        que falta por pagar: el total de sus unidades más las unidades extra
        apartadas, menos lo ya pagado.
        """
        order = self.get_order(order_id)

        if not self._users.is_active_user(user_id):
            raise NotFoundError("User not found")

        if not self._communities.is_member(user_id, order.community_id):
            raise PermissionDeniedError("Only members of the community can pay in its orders")

        order = self._repository.get_for_update(order_id)

        if order is None:
            raise NotFoundError("Order not found")

        if not _is_open(order):
            raise ConflictError("Order is closed")

        now = _now()
        participant = self._repository.get_participant(order.id, user_id)

        if participant is None:
            raise NotFoundError("Participation not found")

        if not self._holds_units(participant, now):
            raise ConflictError("Reservation expired or participation not active: join the order again")

        if participant.amount_due is None:
            raise BusinessRuleViolation("This order has no price to pay")

        amount = self._amount_to_charge(participant, now)

        if amount <= 0:
            raise ConflictError("Nothing to pay")

        participant.reserved_until = now + timedelta(minutes=self._payment_hold_minutes)

        return self._repository.update_participant(participant), amount

    def settle_payment(
        self, order_id: UUID, user_id: UUID, amount: int, approved: bool
    ) -> OrderParticipant | None:
        """Registra el resultado de un pago de Transbank sobre la participación.

        Aprobado: suma lo pagado, incorpora las unidades extra apartadas (si
        siguen apartadas) y marca la participación como pagada cuando cubre el
        total. Rechazado o cancelado: quien ya había pagado pierde solo las
        unidades extra apartadas; quien aún no pagaba conserva su reserva hasta
        que venza, para poder reintentar.
        """
        order = self._repository.get_for_update(order_id)

        if order is None:
            return None

        now = _now()
        participant = self._repository.get_participant(order.id, user_id)

        if participant is None or participant.status != ParticipantStatus.ACTIVE:
            return None

        if approved:
            participant.amount_paid = participant.amount_paid + amount

            if self._pending_valid(participant, now):
                participant.item_quantities = _merge_lines(
                    participant.item_quantities, participant.pending_items
                )
                participant.quantity = sum(
                    (Decimal(str(line["quantity"])) for line in participant.item_quantities),
                    Decimal("0"),
                )
                participant.amount_due = (participant.amount_due or 0) + (participant.pending_amount or 0)
                participant.pending_items = None
                participant.pending_amount = None

            if participant.amount_due is not None and participant.amount_paid >= participant.amount_due:
                participant.payment_status = ParticipantPaymentStatus.CAPTURED
                participant.reserved_until = None
        elif participant.payment_status == ParticipantPaymentStatus.CAPTURED:
            participant.pending_items = None
            participant.pending_amount = None
            participant.reserved_until = None

        return self._repository.update_participant(participant)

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

        if participant.payment_status in (
            ParticipantPaymentStatus.AUTHORIZED,
            ParticipantPaymentStatus.CAPTURED,
        ):
            raise ConflictError("A paid participation cannot be withdrawn")

        participant.status = ParticipantStatus.WITHDRAWN

        return self._repository.update_participant(participant)

    def list_participants(self, order_id: UUID) -> list[OrderParticipant]:
        order = self.get_order(order_id)

        return self._repository.list_participants(order.id)

    # ----------------------------------------------------------------- helpers

    def _price_product(
        self, product_id: str, lots: int, lot_id: str | None = None
    ) -> tuple[ProductInfo, LinePricing]:
        """Precio de `lots` lotes de un producto, según el catálogo."""
        product = self._catalog.get_product(product_id, lot_id)

        if product is None:
            raise NotFoundError(f"Product not found: {product_id}")

        pricing = price_line(
            lots, product.lot_units, product.lot_price, self._shipping_rate_bps
        )

        return product, pricing

    def _prepare_items(self, items: list[OrderItemCreate]) -> list[dict]:
        """Líneas tal como se guardan en `orders.items`.

        Las líneas con precio guardan el cálculo (unidades por lote, precio del
        lote, envío y precio por unidad) como instantánea: si cambian el
        catálogo o la tasa de envío, los pedidos ya creados no se alteran.
        """
        stored = []

        for item in items:
            if not item.is_priced:
                stored.append(item.model_dump(mode="json", exclude_none=True))
                continue

            product, pricing = self._price_product(item.product_id, item.lots, item.lot_id)
            stored.append({
                "product_id": product.id,
                "product_name": product.name,
                "lot_id": product.lot_id,
                "content_amount": product.content_amount,
                "content_unit": product.content_unit,
                "image_url": product.image_url,
                "goal_amount": str(pricing.total_units),
                "unit": product.unit,
                "lots": pricing.lots,
                "lot_units": pricing.lot_units,
                "lot_price": pricing.lot_price,
                "subtotal": pricing.subtotal,
                "shipping_amount": pricing.shipping_amount,
                "unit_price": pricing.unit_price,
            })

        return stored

    @staticmethod
    def _holds_units(participant: OrderParticipant, now: datetime) -> bool:
        """¿Esta participación ocupa unidades del pedido?

        Sí si está ACTIVE y su pago está autorizado/capturado, o si aún no paga
        pero su reserva sigue vigente. Debe coincidir con
        `OrderRepository.sum_active_quantity`.
        """
        if participant.status != ParticipantStatus.ACTIVE:
            return False

        if participant.payment_status in (
            ParticipantPaymentStatus.AUTHORIZED,
            ParticipantPaymentStatus.CAPTURED,
        ):
            return True

        if participant.payment_status == ParticipantPaymentStatus.PENDING:
            return (
                participant.reserved_until is None
                or _as_utc(participant.reserved_until) > now
            )

        return False

    @staticmethod
    def _pending_valid(participant: OrderParticipant, now: datetime) -> bool:
        """¿Tiene unidades extra apartadas y su reserva sigue vigente?"""
        if participant.status != ParticipantStatus.ACTIVE or not participant.pending_items:
            return False

        return participant.reserved_until is None or _as_utc(participant.reserved_until) > now

    def _held_lines(self, participant: OrderParticipant, now: datetime) -> list[dict]:
        """Líneas {product_id, quantity} que esta participación ocupa hoy."""
        lines: list[dict] = []

        if self._holds_units(participant, now):
            lines.extend(participant.item_quantities or [])

        if self._pending_valid(participant, now):
            lines.extend(participant.pending_items)

        return lines

    def _amount_to_charge(self, participant: OrderParticipant, now: datetime) -> int:
        """Lo que falta pagar: unidades propias y extra apartadas, menos lo pagado."""
        pending = participant.pending_amount if self._pending_valid(participant, now) else 0

        return (participant.amount_due or 0) + (pending or 0) - participant.amount_paid

    def _can_manage(self, order: Order, user_id: UUID) -> bool:
        if order.created_by == user_id:
            return True

        return self._communities.has_role(
            user_id, order.community_id, CommunityRole.ADMIN
        )
