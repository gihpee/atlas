"""Люди, их пароли и ключи доступа (DESIGN.md, раздел 14)."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime

import asyncpg
from pydantic import BaseModel

from atlas.core.errors import AtlasError, Invalid, NotFound

KEY_PREFIX = "atlas_"

# Имя при регистрации в вебе; CLI заводит людей и с другими именами.
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
PASSWORD_MIN = 8
PASSWORD_MAX = 256
MAX_ACTIVE_KEYS = 20
KEYS_PER_HOUR = 10

# scrypt: 16 МБ памяти и десятки миллисекунд на проверку.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


@dataclass(frozen=True)
class Human:
    id: int
    name: str


class KeyView(BaseModel):
    id: int
    name: str
    created_at: datetime
    last_used_at: datetime | None


def generate_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def key_digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# Пароли


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    encode = lambda raw: base64.b64encode(raw).decode()  # noqa: E731
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${encode(salt)}${encode(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


# Сверяется, когда человека с таким именем нет: ответ занимает столько же времени.
_ABSENT = hash_password(secrets.token_urlsafe(16))


def check_new_password(password: str) -> None:
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise Invalid(f"Пароль — от {PASSWORD_MIN} до {PASSWORD_MAX} символов.")


def check_name(name: str) -> None:
    if not NAME.match(name):
        raise Invalid("Имя — 2–32 строчные латинские буквы, цифры, «-» и «_», начиная с буквы или цифры.")


# Люди


async def create_human(pool: asyncpg.Pool, name: str, *, key_name: str = "CLI") -> tuple[Human, str]:
    """Заводит человека из CLI и выдаёт ему ключ доступа.

    Ключ возвращается один раз: в базе остаётся только его хеш.
    """
    key = generate_key()
    async with pool.acquire() as connection, connection.transaction():
        try:
            human_id = await connection.fetchval("INSERT INTO humans (name) VALUES ($1) RETURNING id", name)
        except asyncpg.UniqueViolationError:
            raise Invalid(f"Человек «{name}» уже есть.") from None
        await connection.execute(
            "INSERT INTO access_keys (human_id, key_hash, name) VALUES ($1, $2, $3)", human_id, key_digest(key), key_name
        )
    return Human(human_id, name), key


async def register(connection: asyncpg.Connection, name: str, password: str) -> Human:
    """Регистрация в вебе: человек с паролем, без ключей."""
    check_name(name)
    check_new_password(password)
    password_hash = await asyncio.to_thread(hash_password, password)
    try:
        async with connection.transaction():
            human_id = await connection.fetchval(
                "INSERT INTO humans (name, password_hash) VALUES ($1, $2) RETURNING id", name, password_hash
            )
    except asyncpg.UniqueViolationError:
        raise Invalid(f"Имя «{name}» занято.") from None
    return Human(human_id, name)


async def human_by_password(pool: asyncpg.Pool, name: str, password: str) -> Human | None:
    """Находит человека по имени без учёта регистра и паролю."""
    row = await pool.fetchrow(
        "SELECT id, name, password_hash FROM humans WHERE lower(name) = lower($1) AND NOT system", name
    )
    stored = row["password_hash"] if row and row["password_hash"] else _ABSENT
    matches = await asyncio.to_thread(verify_password, password, stored)
    return Human(row["id"], row["name"]) if row and row["password_hash"] and matches else None


async def set_password(pool: asyncpg.Pool, name: str, password: str) -> Human:
    """Пароль из CLI; закрывает веб-сессии человека."""
    check_new_password(password)
    password_hash = await asyncio.to_thread(hash_password, password)
    async with pool.acquire() as connection, connection.transaction():
        row = await connection.fetchrow(
            "UPDATE humans SET password_hash = $2 WHERE name = $1 AND NOT system RETURNING id, name", name, password_hash
        )
        if row is None:
            raise AtlasError(f"Человека «{name}» нет. Завести нового: atlas add-human {name}.")
        await connection.execute("DELETE FROM web_sessions WHERE human_id = $1", row["id"])
    return Human(row["id"], row["name"])


async def change_password(pool: asyncpg.Pool, human: Human, current: str, new: str, keep_session: str) -> None:
    """Смена пароля в вебе; закрывает все веб-сессии, кроме текущей (`keep_session` — хеш её токена)."""
    stored = await pool.fetchval("SELECT password_hash FROM humans WHERE id = $1", human.id)
    if not stored or not await asyncio.to_thread(verify_password, current, stored):
        raise Invalid("Текущий пароль не подошёл.")
    check_new_password(new)
    password_hash = await asyncio.to_thread(hash_password, new)
    async with pool.acquire() as connection, connection.transaction():
        await connection.execute("UPDATE humans SET password_hash = $2 WHERE id = $1", human.id, password_hash)
        await connection.execute(
            "DELETE FROM web_sessions WHERE human_id = $1 AND token_hash <> $2", human.id, keep_session
        )


# Ключи доступа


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
            "INSERT INTO access_keys (human_id, key_hash, name) VALUES ($1, $2, 'CLI')", row["id"], key_digest(key)
        )
    return Human(row["id"], row["name"]), key, revoked


async def human_by_key(pool: asyncpg.Pool, key: str) -> Human | None:
    """Находит владельца действующего ключа и отмечает использование ключа (не чаще раза в минуту)."""
    row = await pool.fetchrow(
        "WITH k AS (SELECT id, human_id FROM access_keys WHERE key_hash = $1 AND revoked_at IS NULL),"
        " used AS (UPDATE access_keys SET last_used_at = now() WHERE id IN (SELECT id FROM k)"
        "  AND (last_used_at IS NULL OR last_used_at < now() - interval '1 minute'))"
        " SELECT h.id, h.name FROM k JOIN humans h ON h.id = k.human_id",
        key_digest(key),
    )
    return Human(row["id"], row["name"]) if row else None


def _key_view(row) -> KeyView:
    return KeyView(id=row["id"], name=row["name"], created_at=row["created_at"], last_used_at=row["last_used_at"])


async def list_keys(pool: asyncpg.Pool, human: Human) -> list[KeyView]:
    rows = await pool.fetch(
        "SELECT id, name, created_at, last_used_at FROM access_keys"
        " WHERE human_id = $1 AND revoked_at IS NULL ORDER BY created_at DESC, id DESC",
        human.id,
    )
    return [_key_view(row) for row in rows]


async def issue_key(pool: asyncpg.Pool, human: Human, name: str) -> tuple[KeyView, str]:
    """Выпуск ключа в вебе; ключ показывается один раз."""
    name = name.strip()
    if not 1 <= len(name) <= 64:
        raise Invalid("Имя ключа — от 1 до 64 символов, например имя машины.")
    key = generate_key()
    async with pool.acquire() as connection, connection.transaction():
        await connection.execute("SELECT 1 FROM humans WHERE id = $1 FOR UPDATE", human.id)
        active, recent = await connection.fetchrow(
            "SELECT count(*) FILTER (WHERE revoked_at IS NULL),"
            " count(*) FILTER (WHERE created_at > now() - interval '1 hour')"
            " FROM access_keys WHERE human_id = $1",
            human.id,
        )
        if active >= MAX_ACTIVE_KEYS:
            raise Invalid(f"Действующих ключей уже {MAX_ACTIVE_KEYS}: отозвать ненужные и выпустить снова.")
        if recent >= KEYS_PER_HOUR:
            raise Invalid(f"Не больше {KEYS_PER_HOUR} ключей в час: повторить позже.")
        row = await connection.fetchrow(
            "INSERT INTO access_keys (human_id, key_hash, name) VALUES ($1, $2, $3)"
            " RETURNING id, name, created_at, last_used_at",
            human.id,
            key_digest(key),
            name,
        )
    return _key_view(row), key


async def revoke_key(pool: asyncpg.Pool, human: Human, key_id: int) -> None:
    revoked = await pool.fetchval(
        "UPDATE access_keys SET revoked_at = now() WHERE id = $1 AND human_id = $2 AND revoked_at IS NULL RETURNING id",
        key_id,
        human.id,
    )
    if revoked is None:
        raise NotFound("Такого действующего ключа нет.")
