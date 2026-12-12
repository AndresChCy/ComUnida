from datetime import datetime, timedelta, timezone
from decimal import Decimal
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
    ParticipantPaymentStatus,
    ParticipantStatus,
)
from app.modules.orders.pricing import amount_due, best_offer, lot_content, unit_price
from app.modules.orders.repositories.order_repository import OrderRepository
from app.modules.orders.schemas.order import (
    OrderCreate,
    OrderItemCreate,
    OrderStatusUpdate,
    ParticipantCreate,
)
from app.modules.orders.schemas.purchase import (
    PurchaseRequestCreate,
    PurchaseRequestSend,
)
from app.shared.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.shared.suppliers_client import (
    ACTIVE_PURCHASE_STATUSES,
    CatalogProduct,
    PurchaseRequestInfo,
    SuppliersClient,
)
from app.shared.users_client import UsersClient


# Un pedido no puede quedar abierto más de una semana: la fecha límite es obligatoria y tiene este tope.
MAX_CLOSING_DAYS = 7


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
        suppliers: SuppliersClient,
        validate_products: bool = True,
        shipping_rate_bps: int = 1000,
        reservation_minutes: int = 0,
        payment_hold_minutes: int = 10,
    ) -> None:
        self._repository = repository
        self._users = users
        self._communities = communities
        self._suppliers = suppliers
        # False = modo transitorio: `product_id` es opaco y no se verifica.
        self._validate_products = validate_products
        self._shipping_rate_bps = shipping_rate_bps
        self._reservation_minutes = reservation_minutes
        self._payment_hold_minutes = payment_hold_minutes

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

        if data.closing_at <= _now():
            raise BusinessRuleViolation("closing_at must be in the future")

        if data.closing_at > _now() + timedelta(days=MAX_CLOSING_DAYS):
            raise BusinessRuleViolation(
                f"closing_at cannot be more than {MAX_CLOSING_DAYS} days from now"
            )

        # Referencias lógicas al catálogo de Suppliers (consulta remota: va al final).
        items = self._resolve_items(data.items)

        order = Order(
            community_id=data.community_id,
            created_by=data.created_by,
            title=data.title,
            description=data.description,
            goal_amount=data.items[0].goal_amount if data.items else data.goal_amount,
            unit=data.items[0].unit if data.items else data.unit,
            items=items,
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

        now = _now()
        existing = self._repository.get_participant(order.id, data.user_id)

        # Una reserva vencida o un pago fallido ya no ocupan unidades: la persona puede
        # volver a intentarlo reutilizando su fila.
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
            selected = {item["product_id"]: Decimal(str(item["quantity"])) for item in item_quantities}
            if set(selected) - set(goals):
                raise BusinessRuleViolation("Participation contains a product not included in the order")
            active_participants = self._repository.list_participants(order.id)
            for product_id, quantity in selected.items():
                committed = sum(
                    Decimal(str(line["quantity"]))
                    for participant in active_participants
                    if self._holds_units(participant, now)
                    for line in (participant.item_quantities or [])
                    if line["product_id"] == product_id
                )
                if committed + quantity > goals[product_id]:
                    raise ConflictError(f"Quantity exceeds the remaining amount for product {product_id}")
            aggregate_quantity = sum(selected.values(), Decimal("0"))

            # Con precio en todas las líneas elegidas, se calcula lo que debe pagar.
            unit_prices = {item["product_id"]: item.get("unit_price") for item in order.items}
            priced = all(unit_prices[product_id] is not None for product_id in selected)
            if priced:
                amount = amount_due(selected, unit_prices)
        else:
            committed = self._repository.sum_active_quantity(order.id, now)
            remaining = order.goal_amount - committed
            if data.quantity is None or data.quantity > remaining:
                raise ConflictError(
                    f"Quantity exceeds the remaining amount of the order ({remaining} {order.unit} left)"
                )
            aggregate_quantity = data.quantity

        # Con precio, las unidades quedan reservadas hasta `reserved_until` mientras la
        # persona paga (0 minutos = sin vencimiento).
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

    # ---------------------------------------------------------------- payments
    # Las usa la API interna que consume el microservicio de pagos.

    def prepare_payment(self, order_id: UUID, user_id: UUID) -> tuple[OrderParticipant, int]:
        """Valida que la persona pueda pagar y devuelve cuánto debe pagar ahora.

        Bloquea el pedido (si otra persona lo está modificando, espera su turno) y aparta
        las unidades unos minutos desde este momento. El monto es lo que falta por pagar.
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

        amount = participant.amount_due - participant.amount_paid

        if amount <= 0:
            raise ConflictError("Nothing to pay")

        participant.reserved_until = now + timedelta(minutes=self._payment_hold_minutes)

        return self._repository.update_participant(participant), amount

    def settle_payment(
        self, order_id: UUID, user_id: UUID, amount: int, approved: bool
    ) -> OrderParticipant | None:
        """Registra el resultado de un pago de Transbank sobre la participación.

        Aprobado: suma lo pagado y, cuando cubre el total, marca la participación como
        pagada. Rechazado o cancelado: la persona conserva su reserva hasta que venza, para
        poder reintentar. Es seguro repetirlo: un aviso aprobado sobre una participación ya
        pagada no suma de nuevo.
        """
        order = self._repository.get_for_update(order_id)

        if order is None:
            return None

        participant = self._repository.get_participant(order.id, user_id)

        if participant is None or participant.status != ParticipantStatus.ACTIVE:
            return None

        if approved and participant.payment_status != ParticipantPaymentStatus.CAPTURED:
            participant.amount_paid = participant.amount_paid + amount

            if participant.amount_due is not None and participant.amount_paid >= participant.amount_due:
                participant.payment_status = ParticipantPaymentStatus.CAPTURED
                participant.reserved_until = None

            participant = self._repository.update_participant(participant)

            # Si este pago completa la meta y ya nadie debe nada, el pedido se cierra solo.
            self._close_if_fully_paid(order)

            return participant

        return participant

    def _close_if_fully_paid(self, order: Order) -> bool:
        """Cierra el pedido (OPEN → CLOSED) cuando la meta está completa y todos pagaron.

        Mientras falte una sola unidad por reunir o una sola persona por pagar, el pedido sigue
        OPEN: nadie nuevo puede sumarse cuando la meta está llena, pero tampoco se da por cerrado
        hasta que quienes reservaron hayan pagado. Se llama con el pedido bloqueado.
        """
        if order.status != OrderStatus.OPEN:
            return False

        now = _now()
        holders = [
            p for p in self._repository.list_participants(order.id) if self._holds_units(p, now)
        ]

        if not holders:
            return False

        # Con una reserva pendiente o un pago sin capturar todavía falta dinero por recibir.
        if any(p.payment_status != ParticipantPaymentStatus.CAPTURED for p in holders):
            return False

        if order.items:
            for item in order.items:
                committed = sum(
                    (
                        Decimal(str(line["quantity"]))
                        for p in holders
                        for line in (p.item_quantities or [])
                        if line["product_id"] == item["product_id"]
                    ),
                    Decimal(0),
                )

                if committed != Decimal(str(item["goal_amount"])):
                    return False
        elif sum((Decimal(str(p.quantity)) for p in holders), Decimal(0)) != order.goal_amount:
            return False

        order.status = OrderStatus.CLOSED
        self._repository.save(order)

        return True

    def list_participants(self, order_id: UUID) -> list[OrderParticipant]:
        order = self.get_order(order_id)

        return self._repository.list_participants(order.id)

    # ------------------------------------------------- solicitudes de compra

    def create_purchase_request(
        self, order_id: UUID, data: PurchaseRequestCreate
    ) -> PurchaseRequestInfo:
        """Pide a Suppliers comprar, para un pedido CLOSED, lotes de sus productos.

        El pedido solo es la *referencia lógica* (`source_order_id`): las
        solicitudes, sus precios y su estado viven en Suppliers.
        """
        order = self.get_order(order_id)

        if not self._users.is_active_user(data.user_id):
            raise NotFoundError("User not found")

        if not self._can_manage(order, data.user_id):
            raise PermissionDeniedError(
                "Only the order creator or a community admin can request purchases"
            )

        # Se bloquea el pedido para que dos solicitudes simultáneas no dupliquen
        # la compra al mismo proveedor. El bloqueo se libera al terminar la petición.
        order = self._repository.get_for_update(order_id)

        if order is None:
            raise NotFoundError("Order not found")

        if order.status != OrderStatus.CLOSED:
            raise ConflictError("Purchase requests can only be created for closed orders")

        snapshots = {item["product_id"]: item for item in (order.items or [])}

        if not snapshots:
            raise BusinessRuleViolation("This order has no catalog products to purchase")

        supplier_id: UUID | None = None
        lines: list[tuple[UUID, int]] = []

        for line in data.items:
            snapshot = snapshots.get(line.product_id)

            if snapshot is None:
                raise BusinessRuleViolation(
                    f"Product {line.product_id} is not part of the order"
                )

            if "supplier_id" not in snapshot:
                raise BusinessRuleViolation(
                    f"Product {line.product_id} is not linked to the catalog"
                )

            # Se vuelve a consultar el catálogo: el producto o la oferta pueden
            # haberse desactivado después de crear el pedido.
            product = self._catalog_product(line.product_id)

            if not any(offer.id == line.lot_offer_id for offer in product.offers):
                raise NotFoundError(
                    f"Lot offer {line.lot_offer_id} not found for product {line.product_id}"
                )

            if supplier_id is None:
                supplier_id = product.supplier_id
            elif product.supplier_id != supplier_id:
                raise BusinessRuleViolation(
                    "All items of a purchase request must belong to the same supplier; "
                    "create one request per supplier"
                )

            lines.append((line.lot_offer_id, line.number_of_lots))

        assert supplier_id is not None  # `items` exige al menos una línea

        # Evita comprar dos veces al mismo proveedor por el mismo pedido.
        for existing in self._suppliers.list_purchase_requests(source_order_id=order.id):
            if existing.supplier_id == supplier_id and existing.status in ACTIVE_PURCHASE_STATUSES:
                raise ConflictError(
                    "The order already has an active purchase request for this supplier"
                )

        return self._suppliers.create_purchase_request(
            supplier_id=supplier_id,
            source_order_id=order.id,
            delivery_address=data.delivery_address,
            contact_email=data.contact_email,
            items=lines,
        )

    def list_purchase_requests(self, order_id: UUID) -> list[PurchaseRequestInfo]:
        order = self.get_order(order_id)

        return self._suppliers.list_purchase_requests(source_order_id=order.id)

    def send_purchase_request(
        self, order_id: UUID, request_id: UUID, data: PurchaseRequestSend
    ) -> PurchaseRequestInfo:
        """Envía por correo (vía Suppliers) una solicitud de este pedido. Reintentable."""
        order = self.get_order(order_id)

        if not self._users.is_active_user(data.user_id):
            raise NotFoundError("User not found")

        if not self._can_manage(order, data.user_id):
            raise PermissionDeniedError(
                "Only the order creator or a community admin can send purchase requests"
            )

        if order.status == OrderStatus.CANCELLED:
            raise ConflictError("Order is cancelled")

        request = self._suppliers.get_purchase_request(request_id)

        # La solicitud debe pertenecer a ESTE pedido (referencia lógica inversa).
        if request.source_order_id != order.id:
            raise NotFoundError("Purchase request not found for this order")

        return self._suppliers.send_purchase_request(request_id)

    # ----------------------------------------------------------------- helpers

    def _resolve_items(self, items: list[OrderItemCreate]) -> list[dict]:
        """Líneas del pedido listas para guardar.

        Cada `product_id` es una referencia lógica (sin clave foránea) al producto
        del catálogo de Suppliers. Se verifica que exista y esté disponible, y se
        guarda un snapshot mínimo (`supplier_id`, `product_name`) para mostrar y
        agrupar sin consultar a Suppliers en cada lectura.
        """
        resolved = []

        for item in items:
            entry = item.model_dump(mode="json")

            if self._validate_products:
                product = self._catalog_product(item.product_id)
                entry["supplier_id"] = str(product.supplier_id)
                entry["product_name"] = product.name

                # Instantánea del precio por unidad (con envío): si Suppliers cambia sus
                # precios después, los pedidos ya creados no se alteran. Sin oferta cobrable
                # en CLP la línea queda sin precio y el pedido no se puede pagar.
                chosen = (
                    self._chosen_offer(product, item)
                    if item.lot_offer_id is not None
                    else best_offer(product.offers, item.unit.value, self._shipping_rate_bps)
                )

                if chosen is not None:
                    offer, price = chosen
                    entry["lot_offer_id"] = str(offer.id)
                    entry["unit_price"] = price
                else:
                    entry["lot_offer_id"] = None
            else:
                # Sin validar contra Suppliers no se puede dar fe del lote: no se guarda.
                entry["lot_offer_id"] = None

            resolved.append(entry)

        return resolved

    def _chosen_offer(self, product: CatalogProduct, item: OrderItemCreate) -> tuple:
        """El lote que la persona eligió como meta, con su precio por unidad.

        La meta es prefijada: debe ser exactamente lo que trae ese lote (en la unidad del pedido)
        y el lote debe poder cobrarse en CLP.
        """
        offer = next((o for o in product.offers if o.id == item.lot_offer_id), None)

        if offer is None:
            raise NotFoundError(
                f"Lot offer {item.lot_offer_id} not found for product {item.product_id}"
            )

        price = unit_price(offer, item.unit.value, self._shipping_rate_bps)

        if price is None:
            raise BusinessRuleViolation(
                "The chosen lot cannot be charged: it needs a CLP price and a content "
                "compatible with the order unit"
            )

        if lot_content(offer, item.unit.value) != item.goal_amount:
            raise BusinessRuleViolation(
                "goal_amount must match the content of the chosen lot"
            )

        return offer, price

    def _catalog_product(self, product_id: str) -> CatalogProduct:
        try:
            catalog_id = UUID(product_id)
        except ValueError:
            raise BusinessRuleViolation(
                "product_id must be the id (UUID) of a catalog product"
            ) from None

        product = self._suppliers.get_product(catalog_id)

        if product is None:
            raise NotFoundError(f"Product not found in the catalog: {product_id}")

        return product

    @staticmethod
    def _holds_units(participant: OrderParticipant, now: datetime) -> bool:
        """¿Esta participación ocupa unidades del pedido?

        Sí si está ACTIVE y su pago está capturado/autorizado, o si aún no paga pero su
        reserva sigue vigente. Debe coincidir con `OrderRepository.sum_active_quantity`.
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

    def _can_manage(self, order: Order, user_id: UUID) -> bool:
        if order.created_by == user_id:
            return True

        return self._communities.has_role(
            user_id, order.community_id, CommunityRole.ADMIN
        )
