"""Этап 5: JSON API интерфейса владельца."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx2

from atlas import openapi_json
from atlas.core import transaction
from atlas.core.decisions import DecisionInput, propose_decision, resolve_decision
from atlas.core.deferred import DeferredInput, save_deferred
from atlas.core.docs import DocInput, SectionInput, edit_section, save_doc
from atlas.core.tasks import ReportInput, TaskInput, move_task, save_task, submit_report
from atlas.humans import create_human

from .conftest import RunningServer
from .core_fixtures import World
from .web_fixtures import PASSWORD, join, register

SCHEMA = Path(__file__).parents[2] / "web/src/api/openapi.json"


def test_openapi_schema_is_current() -> None:
    assert SCHEMA.read_text() == openapi_json(), "схема устарела: uv run atlas openapi > ../web/src/api/openapi.json"


async def run(world: World, function, *args, **kwargs):
    async with transaction(world.pool) as connection:
        return await function(connection, *args, **kwargs)


@asynccontextmanager
async def owner_client(server: RunningServer, world: World, role: str = "owner") -> AsyncIterator[httpx2.AsyncClient]:
    async with httpx2.AsyncClient(base_url=server.url) as http:
        await register(http, "boss")
        await join(world.pool, world.project, "boss", role)
        yield http


async def test_login(server: RunningServer, world: World) -> None:
    async with httpx2.AsyncClient(base_url=server.url) as http:
        assert (await http.get("/api/me")).status_code == 401
        response = await http.post("/api/login", json={"name": "boss", "password": PASSWORD})
        assert response.status_code == 401
        assert response.json()["message"] == "Имя или пароль не подошли."

    async with owner_client(server, world) as http:
        me = await http.get("/api/me")
        assert me.json() == {"human": "boss", "projects": [{"key": "LF", "name": "Looma Float", "role": "owner"}]}
        assert (await http.post("/api/logout")).status_code == 204
        assert (await http.get("/api/me")).status_code == 401
        wrong = await http.post("/api/login", json={"name": "boss", "password": "not it at all"})
        assert wrong.status_code == 401
        again = await http.post("/api/login", json={"name": "BOSS", "password": PASSWORD})
        assert again.status_code == 200, again.text
        assert (await http.get("/api/me")).json()["human"] == "boss"


async def test_access_key_does_not_open_web(server: RunningServer, world: World) -> None:
    """Ключ доступа только для MCP: ни как пароль человека без пароля, ни как пароль вообще."""
    _, key = await create_human(world.pool, "keyholder")
    async with httpx2.AsyncClient(base_url=server.url) as http:
        for name in ("keyholder", "owner"):
            response = await http.post("/api/login", json={"name": name, "password": key})
            assert response.status_code == 401
        assert (await http.post("/api/login", json={"key": key})).status_code == 422


async def test_cookie_flags(server: RunningServer, world: World) -> None:
    async with httpx2.AsyncClient(base_url=server.url) as http:
        response = await register(http, "boss")
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie


async def test_board_and_task(server: RunningServer, world: World) -> None:
    draft = await run(world, save_task, world.coordinator, TaskInput(title="Черновик", goal="g", work="w", checks="c"))
    ready = await run(world, save_task, world.coordinator, TaskInput(title="Готова", goal="g", work="w", checks="c"))
    await run(world, move_task, world.coordinator, ready.ref, "ready")
    executor = await world.executor(ready.ref)
    await run(world, submit_report, executor, ready.ref, ReportInput(done="сделано", checks="тесты"))

    async with owner_client(server, world) as http:
        board = (await http.get("/api/projects/LF/board")).json()
        assert [card["ref"] for card in board["drafts"]] == [draft.ref]
        assert [card["ref"] for card in board["columns"]["submitted"]] == [ready.ref]
        assert board["columns"]["ready"] == []

        page = (await http.get("/api/projects/LF/tasks/2")).json()
        assert page["task"]["reports"][0]["done"] == "сделано"
        assert [event["type"] for event in page["events"]] == [
            "task.created",
            "task.status_changed",
            "task.status_changed",
            "session.started",
            "report.submitted",
            "task.status_changed",
        ]
        assert page["commits"] == []

        missing = await http.get("/api/projects/LF/tasks/9")
        assert (missing.status_code, missing.json()["error"]) == (404, "not_found")
        assert (await http.get("/api/projects/XX/board")).status_code == 404


async def test_resolve_decision(server: RunningServer, world: World) -> None:
    proposed = await run(
        world, propose_decision, world.coordinator, DecisionInput(title="Кэш", question="Нужен?", choice="да")
    )
    accepted = await run(world, propose_decision, world.coordinator, DecisionInput(title="Старое", question="?", choice="x"))
    await run(world, resolve_decision, world.coordinator, accepted.ref, "accept", quote="да")

    async with owner_client(server, world) as http:
        queue = (await http.get("/api/projects/LF/decisions", params={"status": "proposed"})).json()
        assert [d["ref"] for d in queue] == [proposed.ref]
        done = (await http.get("/api/projects/LF/decisions", params={"status": ["accepted", "rejected"]})).json()
        assert [(d["ref"], d["quote"]) for d in done] == [(accepted.ref, "да")]

        stale = await http.post("/api/projects/LF/decisions/1/resolve", json={"outcome": "accept", "base_version": 7})
        assert (stale.status_code, stale.json()["error"]) == (409, "conflict")
        response = await http.post(
            "/api/projects/LF/decisions/1/resolve", json={"outcome": "accept", "choice": "нет", "base_version": 1}
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert (data["status"], data["choice"], data["resolved_by"], data["quote"]) == ("accepted", "нет", "boss", None)
        again = await http.post("/api/projects/LF/decisions/1/resolve", json={"outcome": "reject", "base_version": 2})
        assert again.status_code == 400

        assert (await http.get("/api/projects/LF/decisions/1")).json()["status"] == "accepted"


async def test_docs_journal_deferred_search(server: RunningServer, world: World) -> None:
    await run(
        world,
        save_doc,
        world.coordinator,
        DocInput(
            slug="reference/ops",
            kind="reference",
            title="Эксплуатация",
            sections=[SectionInput(slug="deploy", heading="Выкатка", body="Через staging.")],
        ),
    )
    await run(world, edit_section, world.coordinator, "reference/ops#deploy", "Через staging и prod.", base_version=1)
    await run(world, save_deferred, world.coordinator, DeferredInput(kind="debt", title="Ручной деплой", return_when="CI"))

    async with owner_client(server, world) as http:
        docs = (await http.get("/api/projects/LF/docs")).json()
        assert [(d["ref"], d["sections"]) for d in docs] == [("reference/ops", 1)]
        doc = (await http.get("/api/projects/LF/docs/reference/ops")).json()
        assert doc["sections"][0]["body"] == "Через staging и prod."
        history = (await http.get("/api/projects/LF/docs/reference/ops/sections/deploy/history")).json()
        assert [v["body"] for v in history] == ["Через staging.", "Через staging и prod."]

        months = (await http.get("/api/projects/LF/journal/months")).json()
        assert len(months) == 1 and months[0]["events"] >= 3
        events = (await http.get("/api/projects/LF/journal", params={"month": months[0]["month"]})).json()
        assert [e["type"] for e in events][-4:] == ["doc.created", "section.edited", "deferred.created", "member.joined"]
        assert (await http.get("/api/projects/LF/journal", params={"month": "1999-01"})).json() == []
        assert (await http.get("/api/projects/LF/journal", params={"month": "2026-13"})).status_code == 400

        deferred = (await http.get("/api/projects/LF/deferred", params={"status": "open"})).json()
        assert [d["ref"] for d in deferred] == ["LF-B-1"]
        hits = (await http.get("/api/projects/LF/search", params={"q": "выкатки"})).json()
        assert hits[0]["ref"] == "reference/ops#deploy"


def test_schema_has_typed_board() -> None:
    schema = json.loads(SCHEMA.read_text())
    assert "TaskCard" in schema["components"]["schemas"]
