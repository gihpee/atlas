"""Сквозной цикл задачи через клиент MCP (PLAN.md, этап 2)."""

from __future__ import annotations

import json

import asyncpg
import httpx2

from atlas.core import transaction
from atlas.core.projects import add_area, add_repo, create_project, project_by_key
from atlas.humans import create_human
from atlas.webhooks import signature

from .conftest import RunningServer
from .github_fake import WEBHOOK_SECRET
from .mcp_fixtures import Agent, client

BRIEF = {
    "title": "Топологии движков",
    "goal": "Реплика движка на нескольких узлах",
    "work": "Сделать раскладку рангов по узлам",
    "checks": "Тесты оркестратора",
    "areas": ["orchestrator"],
    "steps": [{"title": "Договор"}, {"title": "Раскладка"}],
}


async def setup(pool: asyncpg.Pool) -> str:
    human, key = await create_human(pool, "owner")
    async with transaction(pool) as connection:
        project = await create_project(connection, "LF", "Looma Float", owner=human)
        await add_area(connection, project, "orchestrator", "looma", ["orchestrator/**"])
    return key


async def test_task_cycle(server: RunningServer, pool: asyncpg.Pool) -> None:
    key = await setup(pool)
    async with client(server, key) as c1, client(server, key) as c2, client(server, key) as c3:
        coordinator, executor, reviewer = Agent(c1), Agent(c2), Agent(c3)

        pack = await coordinator.start(role="coordinator", project="LF")
        assert "# Atlas · LF «Looma Float» · coordinator" in pack

        # Правило проекта по принятому решению.
        decision = await coordinator.call(
            "propose_decision",
            decision={"title": "Коммиты", "question": "Как писать коммиты?", "choice": "conventional commits"},
        )
        assert "quote" in await coordinator.error("resolve_decision", id=decision["ref"], outcome="accept")
        await coordinator.call("resolve_decision", id=decision["ref"], outcome="accept", quote="да, conventional")
        await coordinator.call(
            "save_doc",
            doc={
                "slug": "rules/commits",
                "kind": "rule",
                "title": "Коммиты",
                "sections": [{"slug": "format", "heading": "Формат", "body": "type(scope): что сделано"}],
            },
            basis=decision["ref"],
        )
        await coordinator.call(
            "save_doc",
            doc={
                "slug": "reference/topology",
                "kind": "reference",
                "title": "Топологии",
                "sections": [{"slug": "ranks", "heading": "Ранги", "body": "Ранг 0 — ведущий узел."}],
            },
        )

        saved = await coordinator.call(
            "save_task", task={**BRIEF, "read": [{"ref": "reference/topology#ranks", "note": "раскладка"}]}
        )
        assert (saved["ref"], saved["status"], saved["version"]) == ("LF-1", "draft", 1)
        conflict = await coordinator.error("save_task", task=BRIEF, id="LF-1", base_version=7)
        assert "текущая версия 1" in conflict
        assert "draft" in await executor.error("start_session", role="executor", task="LF-1")
        await coordinator.call("move_task", id="LF-1", status="ready")

        # Исполнитель: первый круг.
        pack = await executor.start(role="executor", task="LF-1")
        for part in ("## Правила", "type(scope): что сделано", "## Бриф", "Сделать раскладку рангов", "Ранг 0 — ведущий узел."):
            assert part in pack
        forbidden = await executor.error("save_task", task=BRIEF, id="LF-1", base_version=1)
        assert "executor" in forbidden
        step = await executor.call("update_step", task="LF-1", step=1, status="done", note="договор в orchestrator/api")
        assert (step["status"], step["version"]) == ("done", 2)
        report = await executor.call(
            "submit_report",
            task="LF-1",
            report={
                "done": "Раскладка сделана",
                "checks": "pytest зелёный",
                "findings": [{"kind": "question", "text": "Ранг 0 всегда на ведущем узле?"}],
            },
        )
        assert (report["status"], report["findings"]) == ("submitted", ["LF-F-1"])

        # Проверяющий возвращает на второй круг.
        pack = await reviewer.start(role="reviewer", task="LF-1")
        assert "## Текущий круг" in pack and "Раскладка сделана" in pack
        review = await reviewer.call(
            "submit_review",
            task="LF-1",
            review={
                "round": 1,
                "kind": "code",
                "verdict": "changes",
                "summary": "Нет проверки пустой топологии",
                "fix_plan": "Добавить проверку и тест",
                "findings": [{"kind": "error", "severity": "major", "text": "Пустая топология падает"}],
            },
        )
        assert (review["status"], review["round"]) == ("in_progress", 2)
        assert review["open_findings"] == ["LF-F-1", "LF-F-2"]

        # Исполнитель: второй круг в той же сессии, после перезапуска клиента ключ тот же.
        assert "Пустая топология падает" in await executor.text("get", id="LF-1")
        await executor.call("update_step", task="LF-1", step=2, status="done")
        report = await executor.call(
            "submit_report", task="LF-1", report={"done": "Проверка добавлена", "checks": "новый тест зелёный"}
        )
        assert report["round"] == 2

        # Новый проверяющий принимает.
        reviewer2 = Agent(c3)
        pack = await reviewer2.start(role="reviewer", task="LF-1")
        assert "## Прошлые круги" in pack and "Добавить проверку и тест" in pack
        review = await reviewer2.call(
            "submit_review",
            task="LF-1",
            review={"round": 2, "kind": "code", "verdict": "accept", "summary": "Хорошо", "fixed": ["LF-F-2"]},
        )
        assert (review["status"], review["open_findings"]) == ("accepted", ["LF-F-1"])

        # Новая сессия координатора видит, что изменилось, и разбирает вопрос исполнителя.
        coordinator = Agent(c1)
        pack = await coordinator.start(role="coordinator", project="LF")
        assert "LF-1 task.status_changed submitted → accepted" in pack
        assert "Закрыто: accepted 1." in pack
        assert "- LF-F-1 (LF-1, круг 1, report) question: Ранг 0 всегда на ведущем узле?" in pack
        triaged = await coordinator.call(
            "triage",
            finding="LF-F-1",
            into="decision",
            payload={"title": "Ведущий узел", "question": "Ранг 0 всегда на ведущем узле?", "default_choice": "да"},
        )
        assert triaged["resolution"] == "LF-D-2"
        pack = await Agent(c1).start(role="coordinator", project="LF")
        assert "LF-D-2 «Ведущий узел» (по умолчанию: да)" in pack
        assert "LF-F-1" not in pack.split("## Открытые находки")[-1]

        found = await coordinator.text("search", query="топологией")
        assert "LF-1" in found and "**" in found
        history = await coordinator.text("get", id="rules/commits#format", history=True)
        assert "основание LF-D-1" in history


async def test_session_errors(server: RunningServer, pool: asyncpg.Pool) -> None:
    key = await setup(pool)
    async with client(server, key) as c:
        agent = Agent(c)
        message = await agent.error("get", session="s_unknown", id="LF-1")
        assert "start_session" in message
        await agent.start(role="coordinator", project="LF")
        assert "Задачи LF-9 нет" in await agent.error("get", id="LF-9")
        assert "Не идентификатор" in await agent.error("get", id="что-то не то")
        assert "role" in await agent.error("start_session", role="owner", project="LF")

    _, other = await create_human(pool, "teammate")
    async with client(server, other) as c:
        message = await Agent(c).error("get", session=agent.session, id="LF-1")
        assert "Ключ сессии не найден" in message


async def test_deploy_cycle(server: RunningServer, pool: asyncpg.Pool, github) -> None:
    key = await setup(pool)
    async with transaction(pool) as connection:
        project = await project_by_key(connection, "LF")
        await add_repo(connection, project, "looma", "https://github.com/LoomaFloat/looma")
    head = github.push("LoomaFloat/looma", "a" * 40, "feat: layout\n\nAtlas-Task: LF-1")

    async with client(server, key) as c1, client(server, key) as c2:
        coordinator, executor = Agent(c1), Agent(c2)
        await coordinator.start(role="coordinator", project="LF")
        await coordinator.call("save_task", task=BRIEF)
        await coordinator.call("move_task", id="LF-1", status="ready")
        await executor.start(role="executor", task="LF-1")
        await executor.call("submit_report", task="LF-1", report={"done": "d", "checks": "c"})

        push = {
            "ref": "refs/heads/main",
            "repository": {"full_name": "LoomaFloat/looma"},
            "commits": [{"id": head, "message": "feat: layout\n\nAtlas-Task: LF-1", "timestamp": "2026-12-08T10:00:00Z"}],
        }
        body = json.dumps(push).encode()
        async with httpx2.AsyncClient() as http:
            response = await http.post(
                f"{server.url}/api/github/webhook",
                content=body,
                headers={
                    "X-GitHub-Event": "push",
                    "X-GitHub-Delivery": "deploy-cycle",
                    "X-Hub-Signature-256": signature(WEBHOOK_SECRET, body),
                    "Content-Type": "application/json",
                },
            )
        assert response.json()["linked"] == ["looma@aaaaaaaaaa → LF-1"]

        deploy = await coordinator.call("record_deploy", repo="looma", sha="aaaaaaa", env="staging")
        assert deploy["deployed_tasks"] == ["LF-1"]
        task = await coordinator.text("get", id="LF-1")
        assert "Статус deployed" in task and "looma@aaaaaaaaaa feat: layout" in task and "[выкачен: staging]" in task
        assert "GitHub" in await coordinator.error("record_deploy", repo="looma", sha="bbbbbbb", env="staging")
