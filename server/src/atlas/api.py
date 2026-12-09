"""JSON API интерфейса (DESIGN.md, разделы 10 и 14).

Вход и ключи — `web_auth`, проекты и их настройки — `web_projects`, здесь — чтение проекта и решения.
Каждый эндпоинт проекта ищет проект среди проектов вошедшего человека: чужой проект для него не существует.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from atlas.core import transaction
from atlas.core.actor import Actor, Project, Role
from atlas.core.decisions import DecisionView, get_decision, list_decisions, resolve_decision
from atlas.core.deferred import DeferredView, list_deferred
from atlas.core.docs import DocKind, DocView, SectionVersionView, get_doc, section_history
from atlas.core.errors import AtlasError, Conflict, Forbidden, Invalid, NotFound, SessionRequired
from atlas.core.git import CommitView, task_commits
from atlas.core.journal import EventView, journal
from atlas.core.projects import project_for
from atlas.core.refs import Kind, numbered, task
from atlas.core.search import Hit, search
from atlas.core.tasks import TaskCard, TaskView, get_task, list_tasks
from atlas.humans import Human
from atlas.web_auth import TooMany, Viewer, pool_of
from atlas.web_auth import router as auth_router
from atlas.web_projects import router as projects_router

router = APIRouter(prefix="/api")

_STATUS = {Invalid: 400, SessionRequired: 401, Forbidden: 403, NotFound: 404, Conflict: 409, TooMany: 429}


def install(app: FastAPI) -> None:
    app.include_router(auth_router)
    app.include_router(projects_router)
    app.include_router(router)

    @app.exception_handler(AtlasError)
    async def atlas_error(request: Request, error: AtlasError) -> JSONResponse:
        status = next((code for kind, code in _STATUS.items() if isinstance(error, kind)), 400)
        return JSONResponse({"error": error.code, "message": error.message}, status)


_pool = pool_of


async def _project(request: Request, key: str, human: Human) -> Project:
    async with _pool(request).acquire() as connection:
        project, _ = await project_for(connection, human, key)
    return project


class Board(BaseModel):
    columns: dict[Literal["ready", "in_progress", "submitted", "deployed", "accepted"], list[TaskCard]]
    drafts: list[TaskCard]
    cancelled: list[TaskCard]


@router.get("/projects/{key}/board")
async def board(key: str, request: Request, human: Viewer) -> Board:
    project = await _project(request, key, human)
    async with _pool(request).acquire() as connection:
        cards = await list_tasks(connection, project)
    groups: dict[str, list[TaskCard]] = defaultdict(list)
    for card in cards:
        groups[card.status].append(card)
    return Board(
        columns={status: groups[status] for status in ("ready", "in_progress", "submitted", "deployed", "accepted")},
        drafts=groups["draft"],
        cancelled=groups["cancelled"],
    )


class TaskPage(BaseModel):
    task: TaskView
    commits: list[CommitView]
    events: list[EventView]


@router.get("/projects/{key}/tasks/{number}")
async def task_page(key: str, number: int, request: Request, human: Viewer) -> TaskPage:
    project = await _project(request, key, human)
    ref = task(project.key, number)
    async with _pool(request).acquire() as connection:
        return TaskPage(
            task=await get_task(connection, project, ref),
            commits=await task_commits(connection, project, ref),
            events=await journal(connection, project, entity=ref),
        )


@router.get("/projects/{key}/decisions")
async def decisions(
    key: str,
    request: Request,
    human: Viewer,
    status: Annotated[list[Literal["proposed", "accepted", "rejected", "superseded"]] | None, Query()] = None,
) -> list[DecisionView]:
    project = await _project(request, key, human)
    async with _pool(request).acquire() as connection:
        return await list_decisions(connection, project, status)


@router.get("/projects/{key}/decisions/{number}")
async def decision(key: str, number: int, request: Request, human: Viewer) -> DecisionView:
    project = await _project(request, key, human)
    async with _pool(request).acquire() as connection:
        return await get_decision(connection, project, numbered(Kind.DECISION, project.key, number))


class ResolveInput(BaseModel):
    outcome: Literal["accept", "reject"]
    choice: str | None = Field(None, description="Выбор, если он отличается от предложенного.")
    base_version: int = Field(description="Версия решения, которое владелец видел.")


@router.post("/projects/{key}/decisions/{number}/resolve")
async def resolve(key: str, number: int, data: ResolveInput, request: Request, human: Viewer) -> DecisionView:
    async with _pool(request).acquire() as connection:
        project, role = await project_for(connection, human, key)
    actor = Actor(human, project, Role.OWNER, is_owner=role == "owner")
    ref = numbered(Kind.DECISION, project.key, number)
    async with transaction(_pool(request)) as connection:
        return await resolve_decision(connection, actor, ref, data.outcome, choice=data.choice, base_version=data.base_version)


class DocSummary(BaseModel):
    ref: str
    kind: DocKind
    title: str
    areas: list[str]
    sections: int
    updated_at: datetime


@router.get("/projects/{key}/docs")
async def docs(key: str, request: Request, human: Viewer) -> list[DocSummary]:
    project = await _project(request, key, human)
    rows = await _pool(request).fetch(
        "SELECT d.slug, d.kind, d.title, d.areas, greatest(d.updated_at, max(s.updated_at)) AS updated_at,"
        " count(s.id) FILTER (WHERE s.removed_at IS NULL) AS sections"
        " FROM documents d LEFT JOIN sections s ON s.document_id = d.id WHERE d.project_id = $1"
        " GROUP BY d.id ORDER BY d.kind, d.slug",
        project.id,
    )
    return [
        DocSummary(
            ref=r["slug"], kind=r["kind"], title=r["title"], areas=r["areas"], sections=r["sections"], updated_at=r["updated_at"]
        )
        for r in rows
    ]


@router.get("/projects/{key}/docs/{slug:path}/sections/{section}/history")
async def history(key: str, slug: str, section: str, request: Request, human: Viewer) -> list[SectionVersionView]:
    project = await _project(request, key, human)
    async with _pool(request).acquire() as connection:
        return await section_history(connection, project, f"{slug}#{section}")


@router.get("/projects/{key}/docs/{slug:path}")
async def doc(key: str, slug: str, request: Request, human: Viewer) -> DocView:
    project = await _project(request, key, human)
    async with _pool(request).acquire() as connection:
        return await get_doc(connection, project, slug)


class Month(BaseModel):
    month: str
    events: int


@router.get("/projects/{key}/journal/months")
async def journal_months(key: str, request: Request, human: Viewer) -> list[Month]:
    project = await _project(request, key, human)
    rows = await _pool(request).fetch(
        "SELECT to_char(date_trunc('month', at), 'YYYY-MM') AS month, count(*) AS events"
        " FROM events WHERE project_id = $1 GROUP BY 1 ORDER BY 1 DESC",
        project.id,
    )
    return [Month(month=r["month"], events=r["events"]) for r in rows]


@router.get("/projects/{key}/journal")
async def journal_month(
    key: str, request: Request, human: Viewer, month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")]
) -> list[EventView]:
    project = await _project(request, key, human)
    year, number = (int(part) for part in month.split("-"))
    if not 1 <= number <= 12:
        raise Invalid("month — в виде 2026-12.")
    since = datetime(year, number, 1, tzinfo=UTC)
    until = datetime(year + number // 12, number % 12 + 1, 1, tzinfo=UTC)
    async with _pool(request).acquire() as connection:
        return await journal(connection, project, since=since - timedelta(microseconds=1), until=until)


@router.get("/projects/{key}/deferred")
async def deferred(
    key: str,
    request: Request,
    human: Viewer,
    status: Annotated[list[Literal["open", "returned", "closed"]] | None, Query()] = None,
) -> list[DeferredView]:
    project = await _project(request, key, human)
    async with _pool(request).acquire() as connection:
        return await list_deferred(connection, project, status)


@router.get("/projects/{key}/search")
async def find(key: str, request: Request, human: Viewer, q: Annotated[str, Query(min_length=1)]) -> list[Hit]:
    project = await _project(request, key, human)
    async with _pool(request).acquire() as connection:
        return await search(connection, project, q)
