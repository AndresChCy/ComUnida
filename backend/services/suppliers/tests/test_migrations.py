"""Las migraciones de Alembic: suben, bajan y coinciden con los modelos."""

import logging
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.shared.config import get_settings
from app.shared.database import Base

ROOT = Path(__file__).resolve().parents[1]

TABLES = {
    "suppliers", "catalog_products", "lot_offers",
    "purchase_requests", "purchase_request_items",
}


@pytest.fixture()
def migrated_url(tmp_path, monkeypatch):
    """Apunta la configuración a un SQLite temporal (alembic/env.py lee DATABASE_URL)."""
    url = f"sqlite:///{tmp_path / 'migrations.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()

    yield url

    get_settings.cache_clear()
    # fileConfig() de alembic/env.py desactiva los loggers existentes: se reactivan.
    for logger in logging.root.manager.loggerDict.values():
        if isinstance(logger, logging.Logger):
            logger.disabled = False


def _config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))

    return config


def _tables(url: str) -> set[str]:
    engine = create_engine(url)

    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def test_upgrade_creates_the_schema_and_downgrade_removes_it(migrated_url):
    command.upgrade(_config(), "head")
    assert _tables(migrated_url) == TABLES

    command.downgrade(_config(), "base")
    assert _tables(migrated_url) == set()

    command.upgrade(_config(), "head")         # y vuelve a subir sin problemas
    assert _tables(migrated_url) == TABLES


def test_migrated_schema_matches_the_models(migrated_url):
    """Si alguien cambia un modelo sin escribir su migración, esta prueba falla."""
    command.upgrade(_config(), "head")

    engine = create_engine(migrated_url)
    try:
        with engine.connect() as connection:
            diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    finally:
        engine.dispose()

    assert diff == [], f"los modelos difieren de la migración: {diff}"


def test_there_is_a_single_linear_history():
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(_config())

    assert len(script.get_heads()) == 1
