"""Autenticación y autorización por JWT, compartidas por REST y gRPC.

Este módulo no depende de FastAPI ni de gRPC: cada interfaz lo usa desde su
borde (`app/dependencies.py` para REST, `app/grpc_server/interceptors.py` para
gRPC), así que las reglas de acceso son idénticas en ambas.

Suppliers NO emite tokens ni guarda credenciales: solo los valida. El servicio
de referencia (community_shopping) todavía no tiene autenticación y Users aún
no existe, así que éste es el contrato que Suppliers exige (ver README):

* Firma: HS256/384/512 con secreto compartido, o RS*/ES* con clave pública.
* Claims obligatorios: `exp`, `sub`. Si se configuran: `iss` y `aud` se validan.
* Permisos: claim `scope` (texto separado por espacios o lista) y/o
  `permissions` (lista). El rol `admin` (claim `roles`) concede todos.
"""

import logging
from dataclasses import dataclass
from enum import StrEnum

import jwt

from app.shared.exceptions import AuthenticationError, PermissionDeniedError

logger = logging.getLogger(__name__)

ADMIN_ROLE = "admin"

_ALLOWED_ALGORITHMS = frozenset(
    {"HS256", "HS384", "HS512", "RS256", "RS384", "RS512", "ES256", "ES384", "ES512"}
)
_MIN_HMAC_KEY_LENGTH = 32


class Permission(StrEnum):
    CATALOG_READ = "catalog:read"          # consultar proveedores, catálogo y ofertas
    CATALOG_WRITE = "catalog:write"        # administrar proveedores, productos y ofertas
    PURCHASES_READ = "purchases:read"      # consultar solicitudes de compra
    PURCHASES_WRITE = "purchases:write"    # crear solicitudes y cambiar su estado
    PURCHASES_SEND = "purchases:send"      # enviar la solicitud al proveedor (correo)


ALL_PERMISSIONS = frozenset(permission.value for permission in Permission)


@dataclass(frozen=True)
class Principal:
    """Quién llama: una persona (vía gateway) o un microservicio."""

    subject: str
    permissions: frozenset[str]

    def has(self, permission: Permission) -> bool:
        return permission.value in self.permissions

    def require(self, permission: Permission) -> None:
        if not self.has(permission):
            raise PermissionDeniedError(f"Missing permission: {permission.value}")


def parse_bearer(header_value: str | None) -> str | None:
    """Extrae el token de un valor `Bearer <token>` (cabecera HTTP o metadata gRPC)."""
    if not header_value:
        return None

    scheme, _, token = header_value.strip().partition(" ")

    if scheme.lower() != "bearer" or not token.strip():
        return None

    return token.strip()


class TokenVerifier:
    def __init__(
        self,
        key: str,
        algorithm: str = "HS256",
        issuer: str | None = None,
        audience: str | None = None,
        leeway_seconds: int = 0,
    ) -> None:
        if algorithm not in _ALLOWED_ALGORITHMS:
            # Nunca se acepta "none" ni algoritmos fuera de la lista.
            raise ValueError(f"Unsupported JWT algorithm: {algorithm!r}")

        if not key:
            raise ValueError("JWT verification key is not configured")

        if algorithm.startswith("HS") and len(key) < _MIN_HMAC_KEY_LENGTH:
            raise ValueError(
                f"JWT_VERIFICATION_KEY must be at least {_MIN_HMAC_KEY_LENGTH} characters "
                "for HMAC algorithms"
            )

        self._key = key
        self._algorithm = algorithm
        self._issuer = issuer
        self._audience = audience
        self._leeway = leeway_seconds

    def verify(self, token: str) -> Principal:
        try:
            claims = jwt.decode(
                token,
                self._key,
                # Lista fija: el algoritmo lo decide la configuración, no el token.
                algorithms=[self._algorithm],
                issuer=self._issuer,
                audience=self._audience,
                leeway=self._leeway,
                options={"require": ["exp", "sub"]},
            )
        except jwt.ExpiredSignatureError:
            raise AuthenticationError("Token has expired") from None
        except jwt.PyJWTError as exc:
            # El motivo exacto va al log; al cliente solo "inválido".
            logger.info("Rejected JWT: %s", exc)
            raise AuthenticationError("Invalid token") from None

        subject = claims.get("sub")

        if not isinstance(subject, str) or not subject.strip():
            raise AuthenticationError("Invalid token")

        return Principal(subject=subject, permissions=_permissions_from(claims))


def _permissions_from(claims: dict) -> frozenset[str]:
    permissions: set[str] = set()

    scope = claims.get("scope")
    if isinstance(scope, str):
        permissions.update(scope.split())
    elif isinstance(scope, list):
        permissions.update(str(item) for item in scope)

    extra = claims.get("permissions")
    if isinstance(extra, list):
        permissions.update(str(item) for item in extra)

    roles = claims.get("roles")
    if isinstance(roles, list) and ADMIN_ROLE in roles:
        permissions.update(ALL_PERMISSIONS)

    return frozenset(permissions)
