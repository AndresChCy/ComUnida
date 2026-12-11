import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://postgres:postgres@localhost:5432/community_shopping"
)


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_str(name: str) -> str | None:
    """La variable sin espacios, o None si falta o está vacía."""
    value = os.getenv(name)

    if value is None or not value.strip():
        return None

    return value.strip()


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    value = os.getenv(name)

    if value is None:
        return default

    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    database_url: str
    # Siembra las comunidades de demostración al arrancar (solo desarrollo).
    seed_communities: bool
    # MODO DEMOSTRACIÓN (solo desarrollo): sin JWT, la identidad la declara el cliente en el
    # cuerpo y Users se sustituye por un directorio ficticio. NO arranca con ENVIRONMENT=production.
    demo_users: bool
    demo_admin_user_id: str
    demo_member_user_id: str
    environment: str = "development"

    # --- Autenticación: JWT RS256 emitidos por Users, validados LOCALMENTE con la clave pública.
    jwt_public_key: str | None = None
    jwt_public_key_path: str | None = None
    jwt_issuer: str = "users-service"
    jwt_audience: str = "community-service"

    # --- Cliente del microservicio Users (credenciales de máquina, OAuth2 client credentials).
    users_service_url: str | None = None
    users_client_id: str | None = None
    users_client_secret: str | None = None
    users_client_secret_file: str | None = None
    users_timeout_seconds: float = 2.0

    # Opcional: credenciales distintas (solo scope `erasure:read-feed`) para el proceso de
    # sincronización de supresiones. Si no se definen, se usan las de arriba.
    privacy_client_id: str | None = None
    privacy_client_secret_value: str | None = None
    privacy_client_secret_file: str | None = None

    cors_allowed_origins: tuple[str, ...] = ("*",)

    # --- Integración con Suppliers (gRPC). Opcional: sin SUPPLIERS_JWT_KEY, 501 solo en lo que lo usa.
    suppliers_grpc_target: str = "localhost:50051"
    suppliers_timeout_seconds: float = 5.0
    # TLS hacia Suppliers. Con CA el canal va cifrado; con certificado y clave de cliente, mTLS.
    suppliers_tls_ca_file: str | None = None
    suppliers_tls_cert_file: str | None = None
    suppliers_tls_key_file: str | None = None
    # False = modo TRANSITORIO: `product_id` opaco, sin verificar contra el catálogo.
    suppliers_validate_products: bool = True
    # Identidad (`sub`) ante Suppliers y clave con la que firma sus tokens de corta duración
    # (MISMO secreto que JWT_VERIFICATION_KEY de Suppliers si es HS256).
    service_name: str = "community_shopping"
    suppliers_jwt_key: str | None = None
    suppliers_jwt_algorithm: str = "HS256"
    suppliers_jwt_issuer: str | None = None
    suppliers_jwt_audience: str | None = "suppliers"
    suppliers_token_ttl_seconds: int = 60
    # Intervalo del proceso que aplica las supresiones de Users (Ley 21.719).
    privacy_sync_interval_seconds: int = 300

    # --- Cobro de participaciones (el cobro lo hace el microservicio de pagos).
    # Tasa de envío estimada, en puntos base: 1000 = 10 %.
    shipping_rate_bps: int = 1000
    # Minutos que se reservan las unidades al unirse, mientras la persona paga. 0 = sin vencimiento.
    reservation_minutes: int = 0
    # Minutos que se apartan las unidades desde que la persona inicia un pago.
    payment_hold_minutes: int = 10
    # Secreto compartido con el servicio de pagos para la API interna (`/internal/v1`).
    # Vacío = la API interna queda deshabilitada (503).
    internal_api_token: str | None = None
    internal_api_token_file: str | None = None

    # ------------------------------------------------------------------
    def public_key_pem(self) -> str | None:
        if self.jwt_public_key and self.jwt_public_key.strip():
            return self.jwt_public_key.replace("\\n", "\n").strip() + "\n"
        if self.jwt_public_key_path:
            return Path(self.jwt_public_key_path).read_text()
        return None

    def users_secret(self) -> str | None:
        if self.users_client_secret_file:
            return Path(self.users_client_secret_file).read_text().strip()
        return self.users_client_secret

    def internal_token(self) -> str | None:
        if self.internal_api_token_file:
            return Path(self.internal_api_token_file).read_text().strip() or None
        return self.internal_api_token

    def privacy_client_secret(self) -> str | None:
        if self.privacy_client_secret_file:
            return Path(self.privacy_client_secret_file).read_text().strip()
        return self.privacy_client_secret_value

    def validate_runtime(self) -> None:
        """Falla al arrancar (en vez de en la primera petición) si la configuración es insegura."""
        if self.demo_users:
            if self.environment.lower() == "production":
                raise RuntimeError("DEMO_USERS=true no está permitido con ENVIRONMENT=production")
            return

        missing = []
        if self.public_key_pem() is None:
            missing.append("JWT_PUBLIC_KEY o JWT_PUBLIC_KEY_PATH")
        if not self.users_service_url:
            missing.append("USERS_SERVICE_URL")
        if not self.users_client_id:
            missing.append("USERS_CLIENT_ID")
        if not self.users_secret():
            missing.append("USERS_CLIENT_SECRET o USERS_CLIENT_SECRET_FILE")
        if missing:
            raise RuntimeError("Configuración incompleta de Users: " + ", ".join(missing))
        if "PRIVATE KEY" in (self.public_key_pem() or ""):
            raise RuntimeError("Este servicio NUNCA debe tener la clave privada: use la pública")
        if self.environment.lower() == "production" and "*" in self.cors_allowed_origins:
            raise RuntimeError("CORS_ALLOWED_ORIGINS no puede ser '*' con ENVIRONMENT=production")


@lru_cache
def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL),
        seed_communities=_env_bool("SEED_COMMUNITIES", default=False),
        demo_users=_env_bool("DEMO_USERS", default=False),
        demo_admin_user_id=os.getenv("DEMO_ADMIN_USER_ID", "00000000-0000-4000-8000-000000000001"),
        demo_member_user_id=os.getenv("DEMO_MEMBER_USER_ID", "00000000-0000-4000-8000-000000000002"),
        environment=os.getenv("ENVIRONMENT", "development"),
        jwt_public_key=os.getenv("JWT_PUBLIC_KEY"),
        jwt_public_key_path=os.getenv("JWT_PUBLIC_KEY_PATH"),
        jwt_issuer=os.getenv("JWT_ISSUER", "users-service"),
        jwt_audience=os.getenv("JWT_AUDIENCE", "community-service"),
        users_service_url=os.getenv("USERS_SERVICE_URL"),
        users_client_id=os.getenv("USERS_CLIENT_ID"),
        users_client_secret=os.getenv("USERS_CLIENT_SECRET"),
        users_client_secret_file=os.getenv("USERS_CLIENT_SECRET_FILE"),
        users_timeout_seconds=float(os.getenv("USERS_TIMEOUT_SECONDS", "2.0")),
        privacy_client_id=os.getenv("PRIVACY_CLIENT_ID"),
        privacy_client_secret_value=os.getenv("PRIVACY_CLIENT_SECRET"),
        privacy_client_secret_file=os.getenv("PRIVACY_CLIENT_SECRET_FILE"),
        cors_allowed_origins=_env_list("CORS_ALLOWED_ORIGINS", ("*",)),
        privacy_sync_interval_seconds=int(os.getenv("PRIVACY_SYNC_INTERVAL_SECONDS", "300")),
        suppliers_grpc_target=os.getenv("SUPPLIERS_GRPC_TARGET", "localhost:50051"),
        suppliers_timeout_seconds=float(os.getenv("SUPPLIERS_TIMEOUT_SECONDS", "5")),
        suppliers_tls_ca_file=_env_str("SUPPLIERS_TLS_CA_FILE"),
        suppliers_tls_cert_file=_env_str("SUPPLIERS_TLS_CERT_FILE"),
        suppliers_tls_key_file=_env_str("SUPPLIERS_TLS_KEY_FILE"),
        suppliers_validate_products=_env_bool("SUPPLIERS_VALIDATE_PRODUCTS", default=True),
        service_name=os.getenv("SERVICE_NAME", "community_shopping"),
        suppliers_jwt_key=_env_str("SUPPLIERS_JWT_KEY"),
        suppliers_jwt_algorithm=os.getenv("SUPPLIERS_JWT_ALGORITHM", "HS256").strip(),
        suppliers_jwt_issuer=_env_str("SUPPLIERS_JWT_ISSUER"),
        suppliers_jwt_audience=_env_str("SUPPLIERS_JWT_AUDIENCE") or "suppliers",
        suppliers_token_ttl_seconds=int(os.getenv("SUPPLIERS_TOKEN_TTL_SECONDS", "60")),
        shipping_rate_bps=int(os.getenv("SHIPPING_RATE_BPS", "1000")),
        reservation_minutes=int(os.getenv("RESERVATION_MINUTES", "0")),
        payment_hold_minutes=int(os.getenv("PAYMENT_HOLD_MINUTES", "10")),
        internal_api_token=_env_str("INTERNAL_API_TOKEN"),
        internal_api_token_file=_env_str("INTERNAL_API_TOKEN_FILE"),
    )
