"""Configuración centralizada (variables de entorno / pydantic-settings)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.core import keys

_PLACEHOLDER_PREFIXES = ("change-me", "changeme", "replace-me")


CsvList = Annotated[list[str], NoDecode]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- General -----------------------------------------------------------
    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    APP_NAME: str = "users-service"
    LOG_LEVEL: str = "INFO"
    ENABLE_DOCS: bool = True

    # --- Base de datos -----------------------------------------------------
    DATABASE_URL: str = "postgresql+asyncpg://users:users@localhost:5432/users"
    DB_ECHO: bool = False

    # --- JWT (RS256) -------------------------------------------------------
    # La clave privada SOLO vive en Users Service. Se entrega por variable de entorno
    # (PEM, admite "\n" literales) o por ruta de archivo (p. ej. Docker/K8s secret).
    JWT_PRIVATE_KEY: SecretStr | None = None
    JWT_PRIVATE_KEY_PATH: Path | None = None
    # Opcional: si no se define se deriva de la privada.
    JWT_PUBLIC_KEY: str | None = None
    JWT_PUBLIC_KEY_PATH: Path | None = None
    JWT_KEY_ID: str | None = None  # `kid` en el header; prepara rotación/JWKS
    JWT_ALGORITHM: Literal["RS256"] = "RS256"
    JWT_ISSUER: str = "users-service"
    # Audiencia propia de Users Service (la que exige para sus propios endpoints).
    JWT_SERVICE_AUDIENCE: str = "users-service"
    # Audiencias (microservicios destinatarios) con las que se emite cada access token.
    JWT_AUDIENCES: CsvList = ["users-service", "community-service", "orders-service"]
    JWT_ACCESS_TOKEN_LIFETIME_SECONDS: int = Field(default=1800, gt=0, le=86400)

    # Vida del token que otros microservicios obtienen con client credentials (corto: se renueva).
    SERVICE_TOKEN_LIFETIME_SECONDS: int = Field(default=600, gt=0, le=3600)

    # --- Tokens de un solo propósito de FastAPI Users (HS256, internos) ---------
    RESET_PASSWORD_TOKEN_SECRET: SecretStr = SecretStr(
        "change-me-reset-secret-at-least-32-chars"
    )
    RESET_PASSWORD_TOKEN_LIFETIME_SECONDS: int = Field(default=3600, gt=0)
    VERIFICATION_TOKEN_SECRET: SecretStr = SecretStr(
        "change-me-verify-secret-at-least-32-chars"
    )
    VERIFICATION_TOKEN_LIFETIME_SECONDS: int = Field(default=86400, gt=0)

    # --- Políticas ---------------------------------------------------------
    REQUIRE_EMAIL_VERIFICATION: bool = False
    PASSWORD_MIN_LENGTH: int = Field(default=10, ge=8)

    # --- Ley 21.719: supresión de datos ------------------------------------
    PRIVACY_RESPONSE_DAYS: int = Field(
        default=30, ge=1, le=30
    )  # art. 11: 30 días corridos
    # True: quien registra una solicitud no puede ejecutarla (dos oficiales distintos).
    PRIVACY_REQUIRE_FOUR_EYES: bool = False

    # --- CORS (restrictivo por defecto: sin orígenes = sin CORS) --------------
    CORS_ALLOWED_ORIGINS: CsvList = []

    # --- Rate limiting de endpoints de autenticación (por proceso) --------------
    # 0 desactiva. Para varias réplicas use el API gateway / Redis (ver README).
    AUTH_RATE_LIMIT_ATTEMPTS: int = Field(default=10, ge=0)
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, gt=0)

    @field_validator("JWT_AUDIENCES", "CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        """Admite listas separadas por comas en variables de entorno."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    # ----------------------------------------------------------------------
    @model_validator(mode="after")
    def _validate(self) -> Settings:
        if self.JWT_SERVICE_AUDIENCE not in self.JWT_AUDIENCES:
            self.JWT_AUDIENCES = [self.JWT_SERVICE_AUDIENCE, *self.JWT_AUDIENCES]

        private = self._read_private_pem()
        if private is None:
            raise ValueError("Defina JWT_PRIVATE_KEY o JWT_PRIVATE_KEY_PATH")
        keys.load_private_key(
            private
        )  # falla al arrancar si no es RSA >= 2048 bits válido
        public = self._read_public_pem()
        if public is not None and not keys.keys_match(private, public):
            raise ValueError("JWT_PUBLIC_KEY no corresponde a JWT_PRIVATE_KEY")

        if self.ENVIRONMENT == "production":
            for name in ("RESET_PASSWORD_TOKEN_SECRET", "VERIFICATION_TOKEN_SECRET"):
                secret = getattr(self, name).get_secret_value()
                if len(secret) < 32 or secret.lower().startswith(_PLACEHOLDER_PREFIXES):
                    raise ValueError(
                        f"{name} debe ser un secreto aleatorio de >= 32 caracteres"
                    )
            if "*" in self.CORS_ALLOWED_ORIGINS:
                raise ValueError("CORS_ALLOWED_ORIGINS no puede ser '*' en producción")
        return self

    def _read_private_pem(self) -> str | None:
        if self.JWT_PRIVATE_KEY is not None:
            value = self.JWT_PRIVATE_KEY.get_secret_value()
            if value.strip():
                return keys.normalize_pem(value)
        if self.JWT_PRIVATE_KEY_PATH is not None:
            return self.JWT_PRIVATE_KEY_PATH.read_text()
        return None

    def _read_public_pem(self) -> str | None:
        if self.JWT_PUBLIC_KEY and self.JWT_PUBLIC_KEY.strip():
            return keys.normalize_pem(self.JWT_PUBLIC_KEY)
        if self.JWT_PUBLIC_KEY_PATH is not None:
            return self.JWT_PUBLIC_KEY_PATH.read_text()
        return None

    # Claves ya validadas -----------------------------------------------------
    @property
    def private_key_pem(self) -> str:
        private = self._read_private_pem()
        assert private is not None  # garantizado por el validador
        keys.load_private_key(private)
        return private

    @property
    def public_key_pem(self) -> str:
        return self._read_public_pem() or keys.derive_public_pem(self.private_key_pem)


@lru_cache
def get_settings() -> Settings:
    return Settings()
