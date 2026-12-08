"""Люди и их ключи доступа."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

import asyncpg

from atlas.core.errors import AtlasError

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


async def reissue_key(pool: asyncpg.Pool, name: str, *, revoke_old: bool = False) -> tuple[Human, str, int]:
    """Выдаёт существующему человеку новый ключ; с revoke_old отзывает его прежние действующие ключи.

    Возвращает человека, новый ключ (показывается один раз) и число отозванных ключей.
    Имя человека уникально (humans.name UNIQUE), поэтому неоднозначности нет.
    """
    key = generate_key()
    async with pool.acquire() as connection, connection.transaction():
        row = await connection.fetchrow("SELECT id, name FROM humans WHERE name = $1 FOR UPDATE", name)
        if row is None:
            raise AtlasError(f"Человека «{name}» нет. Завести нового: atlas add-human {name}.")
        revoked = 0
        if revoke_old:
            revoked = len(
                await connection.fetch(
                    "UPDATE access_keys SET revoked_at = now() WHERE human_id = $1 AND revoked_at IS NULL RETURNING id",
                    row["id"],
                )
            )
        await connection.execute(
            "INSERT INTO access_keys (human_id, key_hash) VALUES ($1, $2)", row["id"], key_digest(key)
        )
    return Human(row["id"], row["name"]), key, revoked


async def human_by_key(pool: asyncpg.Pool, key: str) -> Human | None:
    """Находит владельца действующего ключа."""
    row = await pool.fetchrow(
        "SELECT h.id, h.name FROM access_keys k JOIN humans h ON h.id = k.human_id"
        " WHERE k.key_hash = $1 AND k.revoked_at IS NULL",
        key_digest(key),
    )
    return Human(row["id"], row["name"]) if row else None
