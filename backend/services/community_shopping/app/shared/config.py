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
    # Cómo se valida a los usuarios: "remote" (microservicio Users real, aún
    # pendiente) o "stub" (acepta cualquier id; SOLO para desarrollo/demo).
    users_service_mode: str


@lru_cache
def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL),
        seed_communities=_env_bool("SEED_COMMUNITIES", default=False),
        users_service_mode=os.getenv("USERS_SERVICE_MODE", "remote").strip().lower(),
    )
