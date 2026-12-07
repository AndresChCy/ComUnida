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
    # Duración de un pedido con precio, en días. Debe ser igual (o menor) a la
    # vigencia de la autorización del pago con captura diferida; ajustar al
    # valor real que confirme Transbank.
    order_duration_days: int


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
    )
