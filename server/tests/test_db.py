from __future__ import annotations

import asyncpg

import pytest

from atlas import build_parser
from atlas.core.errors import AtlasError
from atlas.db import migrate
from atlas.humans import create_human, human_by_key, key_digest, reissue_key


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


async def test_reissued_key_works_and_is_stored_as_hash(pool: asyncpg.Pool) -> None:
    human, old_key = await create_human(pool, "owner")

    reissued, new_key, revoked = await reissue_key(pool, "owner")

    assert reissued == human
    assert revoked == 0
    assert new_key != old_key
    assert await human_by_key(pool, new_key) == human
    hashes = {row["key_hash"] for row in await pool.fetch("SELECT key_hash FROM access_keys WHERE human_id = $1", human.id)}
    assert key_digest(new_key) in hashes
    assert new_key not in hashes


async def test_reissue_keeps_old_keys_by_default(pool: asyncpg.Pool) -> None:
    human, old_key = await create_human(pool, "owner")

    await reissue_key(pool, "owner")

    assert await human_by_key(pool, old_key) == human
    assert await pool.fetchval("SELECT count(*) FROM access_keys WHERE revoked_at IS NOT NULL") == 0


async def test_reissue_revoke_old(pool: asyncpg.Pool) -> None:
    human, first_key = await create_human(pool, "owner")
    _, second_key, _ = await reissue_key(pool, "owner")
    long_ago = await pool.fetchval(
        "UPDATE access_keys SET revoked_at = now() - interval '1 day' WHERE key_hash = $1 RETURNING revoked_at",
        key_digest(first_key),
    )

    _, new_key, revoked = await reissue_key(pool, "owner", revoke_old=True)

    assert revoked == 1  # первый ключ уже был отозван, считается только второй
    assert await human_by_key(pool, first_key) is None
    assert await human_by_key(pool, second_key) is None
    assert await human_by_key(pool, new_key) == human
    assert await pool.fetchval("SELECT revoked_at FROM access_keys WHERE key_hash = $1", key_digest(first_key)) == long_ago


async def test_reissue_unknown_name(pool: asyncpg.Pool) -> None:
    await create_human(pool, "owner")

    with pytest.raises(AtlasError, match="nobody"):
        await reissue_key(pool, "nobody", revoke_old=True)

    assert await pool.fetchval("SELECT count(*) FROM access_keys") == 1
    assert await pool.fetchval("SELECT count(*) FROM access_keys WHERE revoked_at IS NOT NULL") == 0


async def test_reissue_does_not_touch_other_humans(pool: asyncpg.Pool) -> None:
    other, other_key = await create_human(pool, "other")
    await create_human(pool, "owner")

    await reissue_key(pool, "owner", revoke_old=True)

    assert await human_by_key(pool, other_key) == other
    assert await pool.fetchval("SELECT count(*) FROM access_keys WHERE human_id = $1", other.id) == 1


def test_reissue_key_arguments() -> None:
    parser = build_parser()

    args = parser.parse_args(["reissue-key", "boss"])
    assert (args.command, args.name, args.revoke_old) == ("reissue-key", "boss", False)
    assert parser.parse_args(["reissue-key", "boss", "--revoke-old"]).revoke_old is True
    with pytest.raises(SystemExit):
        parser.parse_args(["reissue-key"])
