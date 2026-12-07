"""Отложенное (DESIGN.md, раздел 4.8)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from atlas.core.actor import Actor, Project
from atlas.core.errors import Invalid, NotFound
from atlas.core.refs import Kind, numbered, parse_kind
from atlas.core.resolve import existing
from atlas.core.rights import Action, require
from atlas.core.store import Connection, lock_version, next_number, record_event

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
DeferredKind = Literal["deferred", "rejected", "debt", "waiting"]
DeferredStatus = Literal["open", "returned", "closed"]

_FIELDS = ("kind", "title", "now", "concern", "why_not_now", "return_when", "status", "resolution", "source")


class DeferredInput(BaseModel):
    kind: DeferredKind = Field(
        description="deferred — отложено, rejected — отвергнуто, debt — временный обход, waiting — ждёт условия."
    )
    title: NonEmpty
    now: str | None = Field(None, description="Решение сейчас.")
    concern: str | None = Field(None, description="Оговорка: о чём речь.")
    why_not_now: str | None = Field(None, description="Почему не сейчас.")
    return_when: NonEmpty = Field(description="Когда вернуться: условие возврата.")
    status: DeferredStatus = "open"
    resolution: str | None = Field(
        None, description="Для returned — задача или решение, в которые вернулось; для closed — причина."
    )
    source: str | None = Field(None, description="Путь исходного документа при переносе.")


class DeferredView(DeferredInput):
    ref: str
    version: int
    created_at: datetime
    updated_at: datetime


def _view(project: Project, row) -> DeferredView:
    return DeferredView(
        ref=numbered(Kind.DEFERRED, project.key, row["number"]),
        version=row["version"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        **{field: row[field] for field in _FIELDS},
    )


async def get_deferred(connection: Connection, project: Project, ref: str) -> DeferredView:
    parsed = parse_kind(ref, Kind.DEFERRED)
    row = await connection.fetchrow(
        "SELECT * FROM deferred WHERE project_id = $1 AND number = $2", project.id, parsed.number
    )
    if row is None:
        raise NotFound(f"Отложенного {parsed} нет.")
    return _view(project, row)


async def list_deferred(connection: Connection, project: Project, statuses: list[str] | None = None) -> list[DeferredView]:
    rows = await connection.fetch(
        "SELECT * FROM deferred WHERE project_id = $1 AND ($2::text[] IS NULL OR status = ANY($2)) ORDER BY number",
        project.id,
        statuses,
    )
    return [_view(project, row) for row in rows]


async def _check_resolution(connection: Connection, project: Project, data: DeferredInput) -> str | None:
    if data.status == "open":
        return None
    resolution = (data.resolution or "").strip()
    if data.status == "returned":
        if not resolution:
            raise Invalid("Для status=returned нужна resolution — задача или решение, в которые вернулось отложенное.")
        return str(await existing(connection, project, resolution, Kind.TASK, Kind.DECISION))
    if not resolution:
        raise Invalid("Для status=closed нужна resolution — причина закрытия.")
    return resolution


async def save_deferred(
    connection: Connection, actor: Actor, data: DeferredInput, ref: str | None = None, base_version: int | None = None
) -> DeferredView:
    require(actor, Action.DEFERRED_EDIT)
    project = actor.project
    resolution = await _check_resolution(connection, project, data)
    values = data.model_copy(update={"resolution": resolution})
    if ref is None:
        number = await next_number(connection, project.id, Kind.DEFERRED)
        ref = numbered(Kind.DEFERRED, project.key, number)
        await connection.execute(
            "INSERT INTO deferred (project_id, number, kind, title, now, concern, why_not_now, return_when, status,"
            " resolution, source) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)",
            project.id,
            number,
            *(getattr(values, field) for field in _FIELDS),
        )
        await record_event(connection, actor, ref, "deferred.created", {"kind": data.kind, "title": data.title})
        return await get_deferred(connection, project, ref)

    parsed = parse_kind(ref, Kind.DEFERRED)
    ref = str(parsed)
    row = await connection.fetchrow(
        "SELECT * FROM deferred WHERE project_id = $1 AND number = $2 FOR UPDATE", project.id, parsed.number
    )
    if row is None:
        raise NotFound(f"Отложенного {ref} нет.")
    version = await lock_version(connection, "deferred", row["id"], base_version, ref)
    await connection.execute(
        "UPDATE deferred SET kind = $2, title = $3, now = $4, concern = $5, why_not_now = $6, return_when = $7,"
        " status = $8, resolution = $9, source = $10, version = $11, updated_at = now() WHERE id = $1",
        row["id"],
        *(getattr(values, field) for field in _FIELDS),
        version,
    )
    changed = [field for field in _FIELDS if row[field] != getattr(values, field)]
    await record_event(connection, actor, ref, "deferred.edited", {"fields": changed, "status": data.status})
    return await get_deferred(connection, project, ref)
