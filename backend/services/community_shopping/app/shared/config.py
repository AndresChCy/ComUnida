import os
from dataclasses import dataclass
from functools import lru_cache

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


@dataclass(frozen=True)
class Settings:
    database_url: str
    # Siembra las comunidades de demostración al arrancar (solo desarrollo).
    seed_communities: bool
    # Carga el catálogo inicial de productos al arrancar (agrega solo los que faltan).
    seed_catalog: bool
    demo_users: bool
    demo_admin_user_id: str
    demo_member_user_id: str
    # Tasa de envío estimada (ejemplo) en puntos base: 1000 = 10 %.
    shipping_rate_bps: int
    # Minutos que se reservan las unidades mientras la persona paga. 0 = sin
    # vencimiento (valor mientras los pagos no estén implementados).
    reservation_minutes: int
    # Duración de un pedido con precio, en días. Con pago inmediato no depende
    # de Transbank; si se vuelve a captura diferida, debe ser igual o menor a la
    # vigencia de la autorización.
    order_duration_days: int
    # Minutos que se apartan las unidades desde que la persona inicia un pago
    # (y las unidades extra de quien ya pagó, hasta su segundo pago).
    payment_hold_minutes: int
    # Webpay Plus, pago inmediato. Por defecto: entorno de integración de
    # Transbank con sus credenciales públicas de prueba (no son secretos).
    transbank_base_url: str
    transbank_commerce_code: str
    transbank_api_secret: str
    # Dirección pública de esta API (donde Transbank devuelve al navegador) y del
    # frontend (adonde se lo redirige después).
    public_api_url: str
    frontend_url: str


# Credenciales de prueba publicadas por Transbank para su entorno de integración.
_TBK_INTEGRATION_COMMERCE_CODE = "597055555532"
_TBK_INTEGRATION_API_SECRET = (
    "579B532A7440BB0C9079DED94D31EA1615BACEB56610332264630D42D0A36B1C"
)


@lru_cache
def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL),
        seed_communities=_env_bool("SEED_COMMUNITIES", default=False),
        seed_catalog=_env_bool("SEED_CATALOG", default=False),
        demo_users=_env_bool("DEMO_USERS", default=False),
        demo_admin_user_id=os.getenv("DEMO_ADMIN_USER_ID", "00000000-0000-4000-8000-000000000001"),
        demo_member_user_id=os.getenv("DEMO_MEMBER_USER_ID", "00000000-0000-4000-8000-000000000002"),
        shipping_rate_bps=int(os.getenv("SHIPPING_RATE_BPS", "1000")),
        reservation_minutes=int(os.getenv("RESERVATION_MINUTES", "0")),
        order_duration_days=int(os.getenv("ORDER_DURATION_DAYS", "7")),
        payment_hold_minutes=int(os.getenv("PAYMENT_HOLD_MINUTES", "10")),
        transbank_base_url=os.getenv(
            "TRANSBANK_BASE_URL", "https://webpay3gint.transbank.cl"
        ).rstrip("/"),
        transbank_commerce_code=os.getenv(
            "TRANSBANK_COMMERCE_CODE", _TBK_INTEGRATION_COMMERCE_CODE
        ),
        transbank_api_secret=os.getenv(
            "TRANSBANK_API_SECRET", _TBK_INTEGRATION_API_SECRET
        ),
        public_api_url=os.getenv("PUBLIC_API_URL", "http://localhost:8000").rstrip("/"),
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/"),
    )
