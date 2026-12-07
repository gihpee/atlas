from __future__ import annotations

import asyncpg

from atlas.db import migrate
from atlas.humans import create_human, human_by_key, key_digest


async def test_migrate_is_idempotent(pool: asyncpg.Pool) -> None:
    assert await migrate(pool) == []


async def test_key_is_stored_as_hash(pool: asyncpg.Pool) -> None:
    human, key = await create_human(pool, "owner")

    stored = await pool.fetchval("SELECT key_hash FROM access_keys WHERE human_id = $1", human.id)

    assert stored == key_digest(key)
    assert key not in stored


async def test_human_by_key(pool: asyncpg.Pool) -> None:
    human, key = await create_human(pool, "owner")

    assert await human_by_key(pool, key) == human
    assert await human_by_key(pool, key + "x") is None


async def test_revoked_key_is_rejected(pool: asyncpg.Pool) -> None:
    human, key = await create_human(pool, "owner")
    await pool.execute("UPDATE access_keys SET revoked_at = now() WHERE human_id = $1", human.id)

    assert await human_by_key(pool, key) is None
