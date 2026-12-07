"""Люди и их ключи доступа."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

import asyncpg

KEY_PREFIX = "atlas_"


@dataclass(frozen=True)
class Human:
    id: int
    name: str


def generate_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def key_digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


async def create_human(pool: asyncpg.Pool, name: str) -> tuple[Human, str]:
    """Заводит человека и выдаёт ему ключ доступа.

    Ключ возвращается один раз: в базе остаётся только его хеш.
    """
    key = generate_key()
    async with pool.acquire() as connection, connection.transaction():
        human_id = await connection.fetchval("INSERT INTO humans (name) VALUES ($1) RETURNING id", name)
        await connection.execute(
            "INSERT INTO access_keys (human_id, key_hash) VALUES ($1, $2)", human_id, key_digest(key)
        )
    return Human(human_id, name), key


async def human_by_key(pool: asyncpg.Pool, key: str) -> Human | None:
    """Находит владельца действующего ключа."""
    row = await pool.fetchrow(
        "SELECT h.id, h.name FROM access_keys k JOIN humans h ON h.id = k.human_id"
        " WHERE k.key_hash = $1 AND k.revoked_at IS NULL",
        key_digest(key),
    )
    return Human(row["id"], row["name"]) if row else None
