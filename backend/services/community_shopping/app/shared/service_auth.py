"""Autenticación de este servicio ante otros microservicios.

Community Shopping se presenta ante Suppliers con un JWT de CORTA duración
(por defecto 60 s) firmado con un secreto compartido. Cada llamada lleva un
token nuevo, así que no hay credenciales duraderas circulando ni almacenadas
más allá de la clave de firma, que vive solo en la configuración.

Solo se solicitan los permisos que este servicio necesita (mínimo privilegio):
consultar el catálogo y gestionar solicitudes de compra. NUNCA `catalog:write`.

Limitación a tener presente: con un secreto compartido (HS256), quien lo posea
puede acuñar tokens con cualquier permiso. Para aislar servicios entre sí,
usar RS256 con un emisor central (p. ej. Users) o una clave por servicio.
"""

import time

import jwt

_ALLOWED_ALGORITHMS = frozenset(
    {"HS256", "HS384", "HS512", "RS256", "RS384", "RS512", "ES256", "ES384", "ES512"}
)


class ServiceTokenProvider:
    def __init__(
        self,
        *,
        key: str,
        subject: str,
        scopes: tuple[str, ...],
        algorithm: str = "HS256",
        issuer: str | None = None,
        audience: str | None = None,
        ttl_seconds: int = 60,
    ) -> None:
        if algorithm not in _ALLOWED_ALGORITHMS:
            raise ValueError(f"Unsupported JWT algorithm: {algorithm!r}")

        if not key:
            raise ValueError("The signing key is not configured")

        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")

        self._key = key
        self._subject = subject
        self._scopes = " ".join(scopes)
        self._algorithm = algorithm
        self._issuer = issuer
        self._audience = audience
        self._ttl = ttl_seconds

    def token(self) -> str:
        now = int(time.time())
        claims = {
            "sub": self._subject,
            "scope": self._scopes,
            "iat": now,
            "exp": now + self._ttl,
        }

        if self._issuer:
            claims["iss"] = self._issuer

        if self._audience:
            claims["aud"] = self._audience

        return jwt.encode(claims, self._key, algorithm=self._algorithm)
