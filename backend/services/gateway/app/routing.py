"""Tabla de enrutamiento: a qué microservicio va cada ruta pública y quién puede llamarla.

Es una función pura (sin red) para poder probarla exhaustivamente. Lo que NO esté aquí no se
expone: responde 404, y las rutas internas (`/internal`, `/auth/service-token`) nunca salen.

    /api/v1/auth|users|roles|privacy/**          → Users
    /api/v1/users/{id}/communities               → Community  (excepción dentro de /users)
    /api/v1/communities|orders|catalog/**        → Community  (el catálogo es fachada de Suppliers)
    /api/v1/payments                             → Payments   (iniciar un pago; JWT)
    /api/v1/payments/return                      → Payments   (adonde vuelve Transbank; sin token)
    /api/v1/admin/{suppliers|catalog|...}/**     → Suppliers  (solo superusuarios)
"""

import re
from dataclasses import dataclass
from enum import StrEnum

API_PREFIX = "/api/v1"


class Access(StrEnum):
    PUBLIC = "public"   # sin token (registro, login, recuperación de contraseña)
    USER = "user"       # JWT válido de Users
    ADMIN = "admin"     # JWT válido + superusuario activo en Users


class Upstream(StrEnum):
    USERS = "users"
    COMMUNITY = "community"
    SUPPLIERS = "suppliers"
    PAYMENTS = "payments"


@dataclass(frozen=True)
class Route:
    upstream: Upstream
    path: str           # ruta en el microservicio destino (con /api/v1)
    access: Access


_PUBLIC_AUTH = frozenset(
    {"register", "login", "forgot-password", "reset-password", "request-verify-token", "verify"}
)
_USERS_ROOTS = frozenset({"auth", "users", "roles", "privacy"})
_COMMUNITY_ROOTS = frozenset({"communities", "orders", "catalog"})
# Rutas de administración que expone Suppliers (ver su README).
_ADMIN_ROOTS = frozenset({"suppliers", "catalog", "products", "offers", "purchase-requests"})
_UUID = re.compile(r"^[0-9a-fA-F-]{36}$")
_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9._~@:+-]+$")


def _segments(path: str) -> list[str] | None:
    """Segmentos de la ruta bajo /api/v1, o None si no es una ruta válida y segura."""
    if path != API_PREFIX and not path.startswith(API_PREFIX + "/"):
        return None

    parts = path[len(API_PREFIX):].strip("/").split("/")

    if parts == [""]:
        return None

    # Rechaza '.', '..', segmentos vacíos y caracteres raros: evita saltos de ruta.
    if any(part in {".", ".."} or not _SAFE_SEGMENT.match(part) for part in parts):
        return None

    return parts


def resolve(path: str) -> Route | None:
    parts = _segments(path)

    if parts is None:
        return None

    root, rest = parts[0], parts[1:]
    tail = "/".join(parts)

    if root == "auth":
        if rest == ["service-token"]:
            return None                                   # credenciales de máquina: interno

        public = len(rest) == 1 and rest[0] in _PUBLIC_AUTH

        return Route(Upstream.USERS, f"{API_PREFIX}/{tail}", Access.PUBLIC if public else Access.USER)

    if root == "users" and len(rest) == 2 and rest[1] == "communities" and _UUID.match(rest[0]):
        return Route(Upstream.COMMUNITY, f"{API_PREFIX}/{tail}", Access.USER)

    if root == "payments":
        # Solo estas dos rutas. `return` es la dirección a la que Transbank devuelve al navegador
        # de la persona (sin JWT): el propio servicio de pagos la valida con el token de la transacción.
        if not rest:
            return Route(Upstream.PAYMENTS, f"{API_PREFIX}/payments", Access.USER)

        if rest == ["return"]:
            return Route(Upstream.PAYMENTS, f"{API_PREFIX}/payments/return", Access.PUBLIC)

        return None

    if root in _USERS_ROOTS:
        return Route(Upstream.USERS, f"{API_PREFIX}/{tail}", Access.USER)

    if root in _COMMUNITY_ROOTS:
        # Community declara el listado/alta de comunidades como `/communities/` (con barra final) y
        # responde 307 hacia su host interno a quien la omita. Se normaliza aquí para que ni
        # `/communities` ni `/communities/` filtren esa redirección al cliente.
        if root == "communities" and not rest:
            return Route(Upstream.COMMUNITY, f"{API_PREFIX}/communities/", Access.USER)

        return Route(Upstream.COMMUNITY, f"{API_PREFIX}/{tail}", Access.USER)

    if root == "admin" and rest and rest[0] in _ADMIN_ROOTS:
        return Route(Upstream.SUPPLIERS, f"{API_PREFIX}/{'/'.join(rest)}", Access.ADMIN)

    return None
