"""La migración inicial debe producir exactamente el esquema de los modelos."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401
from app.db.base import Base

ROOT = Path(__file__).resolve().parent.parent


def _config(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


async def test_upgrade_head_coincide_con_los_modelos_y_downgrade_funciona(
    tmp_path: Path,
) -> None:
    url = (
        os.environ.get("MIGRATION_TEST_URL")
        or f"sqlite+aiosqlite:///{tmp_path}/migration.db"
    )
    cfg = _config(url)
    engine = create_async_engine(url)
    try:
        await asyncio.to_thread(command.upgrade, cfg, "head")

        async with engine.connect() as conn:
            diffs = await conn.run_sync(
                lambda sync: compare_metadata(
                    MigrationContext.configure(sync, opts={"compare_type": True}),
                    Base.metadata,
                )
            )
            tables = await conn.run_sync(
                lambda sync: set(inspect(sync).get_table_names())
            )
        assert diffs == [], f"La migración no coincide con los modelos: {diffs}"
        assert {"users", "roles", "user_roles"} <= tables

        await asyncio.to_thread(command.downgrade, cfg, "base")
        async with engine.connect() as conn:
            remaining = await conn.run_sync(
                lambda sync: set(inspect(sync).get_table_names())
            )
        assert not ({"users", "roles", "user_roles"} & remaining)
    finally:
        await engine.dispose()
