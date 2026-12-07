"""Общие приёмы хранения: номера, события, версии, связи."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import asyncpg

from atlas.core.actor import Actor
from atlas.core.errors import Conflict, Invalid, NotFound
from atlas.core.refs import Kind

Connection = asyncpg.Connection

# Таблицы с полем version, которые правятся от базовой версии.
VERSIONED = frozenset({"tasks", "task_steps", "decisions", "deferred", "documents", "sections", "findings"})


async def next_number(connection: Connection, project_id: int, kind: Kind) -> int:
    return await connection.fetchval(
        "INSERT INTO counters (project_id, kind, value) VALUES ($1, $2, 1)"
        " ON CONFLICT (project_id, kind) DO UPDATE SET value = counters.value + 1"
        " RETURNING value",
        project_id,
        kind.value,
    )


async def record_event(
    connection: Connection, actor: Actor, entity: str, type: str, data: dict[str, Any] | None = None
) -> None:
    await connection.execute(
        "INSERT INTO events (project_id, human_id, session_id, entity, type, data)"
        " VALUES ($1, $2, $3, $4, $5, $6)",
        actor.project.id,
        actor.human.id,
        actor.session_id,
        entity,
        type,
        data or {},
    )


async def lock_version(connection: Connection, table: str, row_id: int, base_version: int | None, ref: str) -> int:
    """Блокирует строку до конца транзакции и сверяет версию.

    Возвращает следующую версию строки.
    """
    if table not in VERSIONED:
        raise ValueError(f"{table} has no version")
    if base_version is None:
        raise Invalid(f"Для правки {ref} нужна base_version — версия, от которой сделана правка.")
    current = await connection.fetchval(f"SELECT version FROM {table} WHERE id = $1 FOR UPDATE", row_id)
    if current is None:
        raise NotFound(f"{ref} не найден.")
    if current != base_version:
        raise Conflict(ref, current)
    return current + 1


async def set_links(
    connection: Connection,
    project_id: int,
    source: str,
    kind: str,
    targets: Sequence[str | tuple[str, str | None]],
) -> None:
    """Заменяет связи `source` вида `kind` на `targets` в заданном порядке."""
    await connection.execute(
        "DELETE FROM links WHERE project_id = $1 AND source = $2 AND kind = $3", project_id, source, kind
    )
    seen = set()
    for position, item in enumerate(targets):
        target, note = (item, None) if isinstance(item, str) else item
        if target in seen:
            raise Invalid(f"{target} указан дважды.")
        seen.add(target)
        await connection.execute(
            "INSERT INTO links (project_id, source, kind, target, note, position) VALUES ($1, $2, $3, $4, $5, $6)",
            project_id,
            source,
            kind,
            target,
            note,
            position,
        )


async def add_link(connection: Connection, project_id: int, source: str, kind: str, target: str) -> None:
    position = await connection.fetchval(
        "SELECT coalesce(max(position) + 1, 0) FROM links WHERE project_id = $1 AND source = $2 AND kind = $3",
        project_id,
        source,
        kind,
    )
    await connection.execute(
        "INSERT INTO links (project_id, source, kind, target, position) VALUES ($1, $2, $3, $4, $5)"
        " ON CONFLICT DO NOTHING",
        project_id,
        source,
        kind,
        target,
        position,
    )


async def links_from(connection: Connection, project_id: int, source: str, kind: str) -> list[tuple[str, str | None]]:
    rows = await connection.fetch(
        "SELECT target, note FROM links WHERE project_id = $1 AND source = $2 AND kind = $3 ORDER BY position",
        project_id,
        source,
        kind,
    )
    return [(row["target"], row["note"]) for row in rows]


async def links_to(connection: Connection, project_id: int, target: str, kind: str) -> list[str]:
    rows = await connection.fetch(
        "SELECT source FROM links WHERE project_id = $1 AND target = $2 AND kind = $3 ORDER BY source",
        project_id,
        target,
        kind,
    )
    return [row["source"] for row in rows]
