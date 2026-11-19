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
    demo_users: bool
    demo_admin_user_id: str
    demo_member_user_id: str


@lru_cache
def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL),
        seed_communities=_env_bool("SEED_COMMUNITIES", default=False),
        demo_users=_env_bool("DEMO_USERS", default=False),
        demo_admin_user_id=os.getenv("DEMO_ADMIN_USER_ID", "00000000-0000-4000-8000-000000000001"),
        demo_member_user_id=os.getenv("DEMO_MEMBER_USER_ID", "00000000-0000-4000-8000-000000000002"),
    )
