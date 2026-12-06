"""Puebla la base de datos con datos de demostración.

    python -m scripts.seed_demo            # añade lo que falte (idempotente)
    python -m scripts.seed_demo --reset    # BORRA todo y vuelve a sembrar

Es seguro ejecutarlo varias veces: cada registro de demostración tiene un id
fijo, así que solo se crea lo que no existe y no se tocan los datos que hayas
creado tú. Requiere que las migraciones ya estén aplicadas (`alembic upgrade
head`; en Docker Compose lo hace el contenedor `api` antes de arrancar).

Escribe directamente en la base de datos, sin pasar por la API ni por el
cliente de Users (que aún no existe).

Los usuarios de demostración (ids y nombres) están duplicados en el frontend:
frontend/src/usuarios/usuariosDemo.js. Si cambias uno, cambia el otro.
"""

import argparse
import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, inspect

from app.modules.communities.models.community import (
    Community,
    CommunityMember,
    MembershipStatus,
)
from app.modules.communities.roles import CommunityRole
from app.modules.orders.models.order import Order, OrderStatus, UnitOfMeasure
from app.modules.orders.models.order_participant import (
    OrderParticipant,
    ParticipantStatus,
)
from app.shared.database import SessionLocal, engine

# --- Usuarios de demostración -------------------------------------------------
# No existen en ninguna tabla (Users es otro microservicio): son solo UUID.

LAURA = uuid.UUID("00000000-0000-4000-8000-000000000001")
PEDRO = uuid.UUID("00000000-0000-4000-8000-000000000002")
CAMILA = uuid.UUID("00000000-0000-4000-8000-000000000003")
JORGE = uuid.UUID("00000000-0000-4000-8000-000000000004")
VALENTINA = uuid.UUID("00000000-0000-4000-8000-000000000005")
DIEGO = uuid.UUID("00000000-0000-4000-8000-000000000006")

DEMO_USERS = {
    LAURA: "Laura Muñoz",
    PEDRO: "Pedro Soto",
    CAMILA: "Camila Rojas",
    JORGE: "Jorge Fuentes",
    VALENTINA: "Valentina Araya",
    DIEGO: "Diego Pérez",
}

# Los ids de comunidades, pedidos, membresías y participaciones se derivan de
# un nombre con uuid5: así son siempre los mismos y el script es idempotente.
_NAMESPACE = uuid.UUID("c0ffee00-0000-4000-8000-00000000c0de")

A = CommunityRole.ADMIN
M = CommunityRole.MEMBER

W = ParticipantStatus.WITHDRAWN

# --- Datos ---------------------------------------------------------------------
# Comunidad: (clave, nombre, ubicación, descripción, días desde su creación,
#             [(usuario, rol), ...]; el primero es el creador)

COMMUNITIES = [
    (
        "chiguayante",
        "Comunidad Chiguayante",
        "Chiguayante, Concepción",
        "Juntamos pedidos comunitarios para comprar abarrotes al por mayor y "
        "reducir el precio por unidad.",
        240,
        [(LAURA, A), (PEDRO, M), (CAMILA, M), (JORGE, M)],
    ),
    (
        "penco",
        "Comunidad Penco",
        "Penco",
        "Vecinos de Penco que compran verduras, aceite y artículos del hogar "
        "directo a proveedores mayoristas.",
        180,
        [(DIEGO, A), (VALENTINA, M), (CAMILA, M)],
    ),
    (
        "universitario",
        "Barrio Universitario",
        "Concepción",
        "Estudiantes y vecinos del sector universitario compartiendo compras "
        "de café, aseo y despensa.",
        120,
        [(VALENTINA, A), (PEDRO, M), (JORGE, M), (DIEGO, M)],
    ),
    (
        "san-pedro",
        "San Pedro de la Paz",
        "San Pedro de la Paz",
        "Comunidad nueva, todavía sin pedidos. Ideal para probar el estado vacío.",
        20,
        [(JORGE, A), (VALENTINA, M)],
    ),
]

# Pedido: (clave, comunidad, creador, título, descripción, meta, unidad, estado,
#          días hasta el cierre (negativo = ya pasó), días desde su creación,
#          [(usuario, cantidad[, estado]), ...])

ORDERS = [
    (
        "despensa", "chiguayante", LAURA,
        "Despensa compartida",
        "Arroz y lentejas en paquetes de 1 kg. Proveedor: Acuenta. "
        "Retiro en la sede vecinal.",
        "100", UnitOfMeasure.UNIT, OrderStatus.OPEN, 10, 6,
        [(PEDRO, "30"), (CAMILA, "25"), (JORGE, "17")],
    ),
    (
        "limpieza", "chiguayante", LAURA,
        "Limpieza para casa",
        "Detergente y lavalozas por bidón. Casi llegamos a la meta.",
        "40", UnitOfMeasure.UNIT, OrderStatus.OPEN, 12, 4,
        [(LAURA, "10"), (PEDRO, "12"), (CAMILA, "10"), (JORGE, "6")],
    ),
    (
        "harina", "chiguayante", PEDRO,
        "Harina a granel",
        "Sacos de harina sin polvos de hornear. Se reparte por kilos.",
        "200", UnitOfMeasure.KG, OrderStatus.OPEN, 20, 2,
        [(PEDRO, "50"), (JORGE, "40")],
    ),
    (
        "legumbres-octubre", "chiguayante", LAURA,
        "Legumbres de octubre",
        "Pedido ya entregado: porotos, garbanzos y lentejas.",
        "60", UnitOfMeasure.KG, OrderStatus.COMPLETED, -12, 40,
        [(LAURA, "20"), (PEDRO, "15"), (CAMILA, "15"), (JORGE, "10")],
    ),
    (
        "verduras", "penco", DIEGO,
        "Verduras de temporada",
        "Cajas de verduras frescas directo del productor.",
        "80", UnitOfMeasure.KG, OrderStatus.OPEN, 7, 3,
        [(DIEGO, "20"), (VALENTINA, "15")],
    ),
    (
        "aceite", "penco", DIEGO,
        "Aceite de maravilla",
        "Bidones de 5 L. Meta alcanzada, a la espera de la entrega.",
        "24", UnitOfMeasure.L, OrderStatus.CLOSED, -2, 15,
        [(DIEGO, "10"), (VALENTINA, "8"), (CAMILA, "6")],
    ),
    (
        "cafe", "universitario", VALENTINA,
        "Café y té al por mayor",
        "Café de grano y té en hebras para la semana de exámenes.",
        "25", UnitOfMeasure.KG, OrderStatus.OPEN, 9, 5,
        [(VALENTINA, "5"), (PEDRO, "8")],
    ),
    (
        "papel", "universitario", JORGE,
        "Papel higiénico y servilletas",
        "Packs de 48 rollos. Pedro se retiró (ejemplo de participación retirada).",
        "120", UnitOfMeasure.UNIT, OrderStatus.OPEN, 14, 8,
        [(JORGE, "30"), (DIEGO, "20"), (VALENTINA, "25"), (PEDRO, "10", W)],
    ),
]


def _id(*parts: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, ":".join(parts))


def _check_goals() -> None:
    """Los datos de demostración deben respetar la regla de la meta."""
    for key, _, _, _, _, goal, *_, participants in ORDERS:
        committed = sum(
            Decimal(p[1]) for p in participants
            if (p[2] if len(p) > 2 else ParticipantStatus.ACTIVE)
            == ParticipantStatus.ACTIVE
        )
        assert committed <= Decimal(goal), f"El pedido {key!r} supera su meta"


def seed(db, now: datetime) -> dict[str, int]:
    created = {"communities": 0, "members": 0, "orders": 0, "participants": 0}

    for key, name, location, description, age_days, members in COMMUNITIES:
        community_id = _id("community", key)
        community_created = (now - timedelta(days=age_days)).replace(tzinfo=None)

        if db.get(Community, community_id) is None:
            db.add(Community(
                id=community_id,
                name=name,
                description=description,
                location=location,
                created_by=members[0][0],
                created_at=community_created,
            ))
            created["communities"] += 1
            # Los hijos tienen FK: la comunidad debe existir antes de insertarlos.
            db.flush()

        for user_id, role in members:
            member_id = _id("member", key, str(user_id))

            if db.get(CommunityMember, member_id) is None:
                db.add(CommunityMember(
                    id=member_id,
                    user_id=user_id,
                    community_id=community_id,
                    role=role,
                    status=MembershipStatus.ACTIVE,
                    joined_at=now - timedelta(days=age_days),
                ))
                created["members"] += 1

    db.flush()

    for (
        key, community_key, creator, title, description, goal, unit, status,
        closing_in_days, age_days, participants,
    ) in ORDERS:
        order_id = _id("order", key)

        if db.get(Order, order_id) is None:
            db.add(Order(
                id=order_id,
                community_id=_id("community", community_key),
                created_by=creator,
                title=title,
                description=description,
                goal_amount=Decimal(goal),
                unit=unit,
                status=status,
                closing_at=now + timedelta(days=closing_in_days),
                created_at=now - timedelta(days=age_days),
            ))
            created["orders"] += 1
            db.flush()

        for index, participant in enumerate(participants):
            user_id, quantity, *rest = participant
            participant_id = _id("participant", key, str(user_id))

            if db.get(OrderParticipant, participant_id) is None:
                db.add(OrderParticipant(
                    id=participant_id,
                    order_id=order_id,
                    user_id=user_id,
                    quantity=Decimal(quantity),
                    status=rest[0] if rest else ParticipantStatus.ACTIVE,
                    # Escalonado para que el orden de llegada sea estable.
                    joined_at=now - timedelta(days=age_days)
                    + timedelta(hours=index + 1),
                ))
                created["participants"] += 1

    db.commit()

    return created


def reset(db) -> None:
    """Vacía TODAS las tablas del servicio (hijos primero, por las FK)."""
    for model in (OrderParticipant, Order, CommunityMember, Community):
        db.execute(delete(model))

    db.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--reset",
        action="store_true",
        help="BORRA todos los datos (comunidades, pedidos, miembros y "
             "participaciones) antes de sembrar. Solo para desarrollo.",
    )
    args = parser.parse_args(argv)

    if not inspect(engine).has_table("communities"):
        print(
            "ERROR: no existen las tablas. Aplica primero las migraciones:\n"
            "  alembic upgrade head",
            file=sys.stderr,
        )
        return 1

    _check_goals()

    with SessionLocal() as db:
        if args.reset:
            print("--reset: borrando todos los datos existentes...")
            reset(db)

        created = seed(db, datetime.now(timezone.utc))

    print("Datos de demostración listos:")
    for label, count in created.items():
        print(f"  {label:<13} {count} nuevos")
    if not any(created.values()):
        print("  (ya estaban sembrados; usa --reset para restaurarlos)")

    print("\nUsuarios de demostración (úsalos desde el selector del frontend):")
    for user_id, name in DEMO_USERS.items():
        print(f"  {user_id}  {name}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
