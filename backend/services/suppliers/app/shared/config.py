import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

_DEFAULT_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/suppliers"


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_str(name: str) -> str | None:
    """Devuelve la variable sin espacios, o None si falta o está vacía."""
    value = os.getenv(name)

    if value is None or not value.strip():
        return None

    return value.strip()


@dataclass(frozen=True)
class Settings:
    app_env: str
    log_level: str
    database_url: str

    # --- gRPC (interfaz entre microservicios) --------------------------------
    grpc_enabled: bool
    grpc_host: str
    grpc_port: int
    grpc_shutdown_grace: float
    # TLS: si hay certificado y clave, el servidor gRPC usa un puerto seguro.
    # Con `grpc_tls_client_ca_file` además exige certificado de cliente (mTLS).
    grpc_tls_cert_file: str | None
    grpc_tls_key_file: str | None
    grpc_tls_client_ca_file: str | None

    # --- Autenticación JWT (compartida por REST y gRPC) ----------------------
    # HS256/384/512: secreto compartido. RS*/ES*: clave pública en formato PEM.
    jwt_verification_key: str | None
    jwt_algorithm: str
    jwt_issuer: str | None
    jwt_audience: str | None
    jwt_leeway_seconds: int

    # --- Correo (SMTP; Mailpit en desarrollo) --------------------------------
    smtp_host: str
    smtp_port: int
    smtp_username: str | None
    smtp_password: str | None
    smtp_starttls: bool
    smtp_use_ssl: bool
    smtp_timeout: float
    mail_from: str

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        database_url=os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL),
        grpc_enabled=_env_bool("GRPC_ENABLED", default=True),
        grpc_host=os.getenv("GRPC_HOST", "0.0.0.0"),
        grpc_port=int(os.getenv("GRPC_PORT", "50051")),
        grpc_shutdown_grace=float(os.getenv("GRPC_SHUTDOWN_GRACE_SECONDS", "5")),
        grpc_tls_cert_file=_env_str("GRPC_TLS_CERT_FILE"),
        grpc_tls_key_file=_env_str("GRPC_TLS_KEY_FILE"),
        grpc_tls_client_ca_file=_env_str("GRPC_TLS_CLIENT_CA_FILE"),
        jwt_verification_key=_env_str("JWT_VERIFICATION_KEY"),
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256").strip(),
        jwt_issuer=_env_str("JWT_ISSUER"),
        jwt_audience=_env_str("JWT_AUDIENCE"),
        jwt_leeway_seconds=int(os.getenv("JWT_LEEWAY_SECONDS", "10")),
        smtp_host=os.getenv("SMTP_HOST", "localhost"),
        smtp_port=int(os.getenv("SMTP_PORT", "1025")),
        smtp_username=_env_str("SMTP_USERNAME"),
        smtp_password=_env_str("SMTP_PASSWORD"),
        smtp_starttls=_env_bool("SMTP_STARTTLS", default=False),
        smtp_use_ssl=_env_bool("SMTP_USE_SSL", default=False),
        smtp_timeout=float(os.getenv("SMTP_TIMEOUT_SECONDS", "10")),
        mail_from=os.getenv("MAIL_FROM", "compras@community-shopping.local"),
    )
