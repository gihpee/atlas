"""Подключение к Postgres и миграции.

Миграции — пронумерованные SQL-файлы в `migrations/`.
Применённые записываются в таблицу `schema_migrations`;
каждый файл применяется в своей транзакции.
"""

from __future__ import annotations

import json
from pathlib import Path

import asyncpg

MIGRATIONS = Path(__file__).resolve().parent / "migrations"

# Блокировка не даёт двум процессам применять миграции одновременно.
_MIGRATION_LOCK = 0x41544C41  # "ATLA"


async def create_pool(database_url: str) -> asyncpg.Pool:
    return await asyncpg.create_pool(database_url, min_size=1, max_size=10, init=_init_connection)


async def _init_connection(connection: asyncpg.Connection) -> None:
    await connection.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def migrate(pool: asyncpg.Pool, folder: Path = MIGRATIONS) -> list[str]:
    """Применяет неприменённые миграции по порядку имён.

    Возвращает имена применённых файлов.
    """
    async with pool.acquire() as connection:
        await connection.execute("SELECT pg_advisory_lock($1)", _MIGRATION_LOCK)
        try:
            await connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " name text PRIMARY KEY,"
                " applied_at timestamptz NOT NULL DEFAULT now())"
            )
            done = {row["name"] for row in await connection.fetch("SELECT name FROM schema_migrations")}
            applied = []
            for path in sorted(folder.glob("*.sql")):
                if path.name in done:
                    continue
                async with connection.transaction():
                    await connection.execute(path.read_text(encoding="utf-8"))
                    await connection.execute("INSERT INTO schema_migrations (name) VALUES ($1)", path.name)
                applied.append(path.name)
            return applied
        finally:
            await connection.execute("SELECT pg_advisory_unlock($1)", _MIGRATION_LOCK)
