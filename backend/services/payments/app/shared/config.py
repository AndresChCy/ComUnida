import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_DEFAULT_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/payments"

# Credenciales de prueba publicadas por Transbank para su entorno de integración.
_TBK_INTEGRATION_COMMERCE_CODE = "597055555532"
_TBK_INTEGRATION_API_SECRET = (
    "579B532A7440BB0C9079DED94D31EA1615BACEB56610332264630D42D0A36B1C"
)


@dataclass(frozen=True)
class Settings:
    database_url: str
    # Webpay Plus, pago inmediato. Por defecto: entorno de integración de
    # Transbank con sus credenciales públicas de prueba (no son secretos).
    transbank_base_url: str
    transbank_commerce_code: str
    transbank_api_secret: str
    # Dirección pública de ESTE servicio (donde Transbank devuelve al navegador)
    # y del frontend (adonde se lo redirige después).
    public_api_url: str
    frontend_url: str
    # Microservicio community_shopping (dueño de pedidos y participaciones).
    orders_service_url: str
    # Secreto compartido para las llamadas internas entre servicios.
    internal_api_token: str
    orders_service_timeout: float
    environment: str = "development"
    # Autenticación: JWT RS256 de Users, validado LOCALMENTE con su clave pública.
    # Este servicio tiene su PROPIA audiencia: Users debe incluirla en JWT_AUDIENCES.
    jwt_public_key: str | None = None
    jwt_public_key_path: str | None = None
    jwt_issuer: str = "users-service"
    jwt_audience: str = "payments-service"
    # El CORS lo resuelve el gateway; vacío = el servicio no se expone a navegadores.
    cors_allowed_origins: tuple[str, ...] = ()
    internal_api_token_file: str | None = None

    def public_key_pem(self) -> str | None:
        if self.jwt_public_key and self.jwt_public_key.strip():
            return self.jwt_public_key.replace("\\n", "\n").strip() + "\n"
        if self.jwt_public_key_path:
            return Path(self.jwt_public_key_path).read_text()
        return None

    def internal_token(self) -> str:
        if self.internal_api_token_file:
            return Path(self.internal_api_token_file).read_text().strip()
        return self.internal_api_token

    def validate_runtime(self) -> None:
        """Falla al arrancar (no en el primer pago) si la configuración es insegura."""
        missing = []
        if self.public_key_pem() is None:
            missing.append("JWT_PUBLIC_KEY o JWT_PUBLIC_KEY_PATH")
        if not self.internal_token():
            missing.append("INTERNAL_API_TOKEN o INTERNAL_API_TOKEN_FILE")
        if missing:
            raise RuntimeError("Configuración incompleta de Payments: " + ", ".join(missing))
        if "PRIVATE KEY" in (self.public_key_pem() or ""):
            raise RuntimeError("Este servicio NUNCA debe tener la clave privada: use la pública")
        if self.environment.lower() == "production" and "*" in self.cors_allowed_origins:
            raise RuntimeError("CORS_ALLOWED_ORIGINS no puede ser '*' con ENVIRONMENT=production")


@lru_cache
def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL),
        transbank_base_url=os.getenv(
            "TRANSBANK_BASE_URL", "https://webpay3gint.transbank.cl"
        ).rstrip("/"),
        transbank_commerce_code=os.getenv(
            "TRANSBANK_COMMERCE_CODE", _TBK_INTEGRATION_COMMERCE_CODE
        ),
        transbank_api_secret=os.getenv(
            "TRANSBANK_API_SECRET", _TBK_INTEGRATION_API_SECRET
        ),
        public_api_url=os.getenv("PUBLIC_API_URL", "http://localhost:8001").rstrip("/"),
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/"),
        orders_service_url=os.getenv(
            "ORDERS_SERVICE_URL", "http://localhost:8000"
        ).rstrip("/"),
        internal_api_token=os.getenv("INTERNAL_API_TOKEN", ""),
        orders_service_timeout=float(os.getenv("ORDERS_SERVICE_TIMEOUT", "5")),
        environment=os.getenv("ENVIRONMENT", "development"),
        jwt_public_key=os.getenv("JWT_PUBLIC_KEY"),
        jwt_public_key_path=os.getenv("JWT_PUBLIC_KEY_PATH") or None,
        jwt_issuer=os.getenv("JWT_ISSUER", "users-service"),
        jwt_audience=os.getenv("JWT_AUDIENCE", "payments-service"),
        cors_allowed_origins=tuple(
            item.strip() for item in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if item.strip()
        ),
        internal_api_token_file=os.getenv("INTERNAL_API_TOKEN_FILE") or None,
    )
