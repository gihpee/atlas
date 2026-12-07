"""Журнал событий: лента задачи, сводка координатора, журнал по месяцам в интерфейсе."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel

from atlas.core.actor import Project
from atlas.core.store import Connection


class EventView(BaseModel):
    id: int
    at: datetime
    human: str
    role: str | None
    entity: str
    type: str
    data: dict[str, Any]


async def journal(
    connection: Connection,
    project: Project,
    since: datetime | None = None,
    until: datetime | None = None,
    entity: str | None = None,
    exclude_session: int | None = None,
    limit: int | None = None,
    newest_first: bool = False,
) -> list[EventView]:
    """События проекта в промежутке `[since, until)`.

    `limit` при `newest_first=False` берёт последние `limit` событий, но отдаёт их по порядку.
    """
    rows = await connection.fetch(
        """
        SELECT * FROM (
            SELECT e.id, e.at, h.name AS human, s.role, e.entity, e.type, e.data
            FROM events e
            JOIN humans h ON h.id = e.human_id
            LEFT JOIN sessions s ON s.id = e.session_id
            WHERE e.project_id = $1
              AND ($2::timestamptz IS NULL OR e.at > $2)
              AND ($3::timestamptz IS NULL OR e.at < $3)
              AND ($4::text IS NULL OR e.entity = $4)
              AND ($5::bigint IS NULL OR e.session_id IS DISTINCT FROM $5)
            ORDER BY e.id DESC
            LIMIT $6
        ) last
        ORDER BY id """
        + ("DESC" if newest_first else "ASC"),
        project.id,
        since,
        until,
        entity,
        exclude_session,
        limit,
    )
    return [EventView(**dict(row)) for row in rows]


async def count_events(connection: Connection, project: Project, since: datetime | None, exclude_session: int | None) -> int:
    return await connection.fetchval(
        "SELECT count(*) FROM events WHERE project_id = $1 AND ($2::timestamptz IS NULL OR at > $2)"
        " AND ($3::bigint IS NULL OR session_id IS DISTINCT FROM $3)",
        project.id,
        since,
        exclude_session,
    )


def describe(event: EventView) -> str:
    """Одна строка события для пакета контекста."""
    who = f"{event.human}/{event.role}" if event.role else event.human
    data = event.data
    match event.type:
        case "task.status_changed":
            detail = f"{data.get('from')} → {data.get('to')}"
        case "decision.resolved":
            detail = data.get("outcome", "")
            if data.get("quote"):
                detail += f" «{data['quote']}»"
        case "finding.triaged":
            detail = f"→ {data.get('into')}: {data.get('resolution')}"
        case "review.submitted":
            detail = f"круг {data.get('round')}, {data.get('kind')}, {data.get('verdict')}"
        case "report.submitted":
            detail = f"круг {data.get('round')}, находок {len(data.get('findings', []))}"
        case "step.updated":
            detail = f"шаг {data.get('step')}" + (f" → {data['status']}" if data.get("status") else "")
        case _:
            title = data.get("title")
            detail = f"«{title}»" if title else ""
    return f"{event.at:%m-%d %H:%M} {event.entity} {event.type} {detail}".rstrip() + f" ({who})"
