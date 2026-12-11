"""Configuración del API Gateway (solo variables de entorno)."""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


def _csv(name: str, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    value = os.getenv(name)

    if value is None:
        return default

    return tuple(item.strip() for item in value.split(",") if item.strip())


def _str(name: str) -> str | None:
    value = os.getenv(name)

    return value.strip() if value and value.strip() else None


def _read_file(path: str | None) -> str | None:
    return Path(path).read_text().strip() if path else None


@dataclass(frozen=True)
class Settings:
    environment: str = "development"

    # --- Microservicios internos (red privada; nunca se publican).
    users_url: str | None = None
    community_url: str | None = None
    suppliers_url: str | None = None
    payments_url: str | None = None
    upstream_timeout_seconds: float = 10.0

    # --- Autenticación de usuarios: JWT RS256 de Users, validado LOCALMENTE (clave pública).
    # El gateway tiene su PROPIA audiencia: Users debe incluirla en JWT_AUDIENCES.
    jwt_public_key: str | None = None
    jwt_public_key_path: str | None = None
    jwt_issuer: str = "users-service"
    jwt_audience: str = "api-gateway"

    # --- Administración de Suppliers (solo superusuarios). Sin clave → esas rutas responden 501.
    suppliers_jwt_key: str | None = None
    suppliers_jwt_key_file: str | None = None
    suppliers_jwt_algorithm: str = "HS256"
    suppliers_jwt_issuer: str | None = None
    suppliers_jwt_audience: str = "suppliers"
    suppliers_token_ttl_seconds: int = 60
    # Cuánto se recuerda que un usuario es administrador (acota el efecto de revocar el rol).
    admin_cache_ttl_seconds: int = 30

    cors_allowed_origins: tuple[str, ...] = ()
    max_body_bytes: int = 1_048_576

    # ------------------------------------------------------------------
    def public_key_pem(self) -> str | None:
        if self.jwt_public_key and self.jwt_public_key.strip():
            return self.jwt_public_key.replace("\\n", "\n").strip() + "\n"

        return _read_file(self.jwt_public_key_path)

    def suppliers_key(self) -> str | None:
        return self.suppliers_jwt_key or _read_file(self.suppliers_jwt_key_file)

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def validate_runtime(self) -> None:
        """Falla al arrancar (no en la primera petición) si la configuración es insegura."""
        missing = [
            name
            for name, value in (
                ("USERS_URL", self.users_url),
                ("COMMUNITY_URL", self.community_url),
                ("SUPPLIERS_URL", self.suppliers_url),
                ("PAYMENTS_URL", self.payments_url),
                ("JWT_PUBLIC_KEY o JWT_PUBLIC_KEY_PATH", self.public_key_pem()),
            )
            if not value
        ]

        if missing:
            raise RuntimeError("Configuración incompleta del gateway: " + ", ".join(missing))

        if "PRIVATE KEY" in (self.public_key_pem() or ""):
            raise RuntimeError("El gateway NUNCA debe tener la clave privada de Users: use la pública")

        key = self.suppliers_key()

        if key and self.suppliers_jwt_algorithm.startswith("HS") and len(key) < 32:
            raise RuntimeError("SUPPLIERS_JWT_KEY debe tener al menos 32 caracteres (HMAC)")

        if self.is_production and "*" in self.cors_allowed_origins:
            raise RuntimeError("CORS_ALLOWED_ORIGINS no puede ser '*' con ENVIRONMENT=production")


@lru_cache
def get_settings() -> Settings:
    return Settings(
        environment=os.getenv("ENVIRONMENT", "development"),
        users_url=_str("USERS_URL"),
        community_url=_str("COMMUNITY_URL"),
        suppliers_url=_str("SUPPLIERS_URL"),
        payments_url=_str("PAYMENTS_URL"),
        upstream_timeout_seconds=float(os.getenv("UPSTREAM_TIMEOUT_SECONDS", "10")),
        jwt_public_key=os.getenv("JWT_PUBLIC_KEY"),
        jwt_public_key_path=_str("JWT_PUBLIC_KEY_PATH"),
        jwt_issuer=os.getenv("JWT_ISSUER", "users-service"),
        jwt_audience=os.getenv("JWT_AUDIENCE", "api-gateway"),
        suppliers_jwt_key=_str("SUPPLIERS_JWT_KEY"),
        suppliers_jwt_key_file=_str("SUPPLIERS_JWT_KEY_FILE"),
        suppliers_jwt_algorithm=os.getenv("SUPPLIERS_JWT_ALGORITHM", "HS256").strip(),
        suppliers_jwt_issuer=_str("SUPPLIERS_JWT_ISSUER"),
        suppliers_jwt_audience=os.getenv("SUPPLIERS_JWT_AUDIENCE", "suppliers"),
        suppliers_token_ttl_seconds=int(os.getenv("SUPPLIERS_TOKEN_TTL_SECONDS", "60")),
        admin_cache_ttl_seconds=int(os.getenv("ADMIN_CACHE_TTL_SECONDS", "30")),
        cors_allowed_origins=_csv("CORS_ALLOWED_ORIGINS"),
        max_body_bytes=int(os.getenv("MAX_BODY_BYTES", "1048576")),
    )
