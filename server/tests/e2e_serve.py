"""Сервис для теста Playwright: отдельная база, пройденный цикл задачи, известные имя и пароль владельца.

Регистрация открыта (ATLAS_SIGNUP=open): тесты заводят новых людей через интерфейс.

    uv run python -m tests.e2e_serve --port 8765 --credentials-file ../web/e2e/.owner
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import signal
from pathlib import Path

import asyncpg
import uvicorn

from atlas.app import create_app
from atlas.config import Settings
from atlas.core import transaction
from atlas.core.decisions import DecisionInput, propose_decision, resolve_decision
from atlas.core.docs import DocInput, SectionInput, save_doc
from atlas.core.findings import triage
from atlas.core.projects import add_area, create_project
from atlas.core.sessions import start_session
from atlas.core.tasks import FindingInput, ReportInput, ReviewInput, StepInput, TaskInput, move_task, save_task, submit_report, submit_review, update_step
from atlas.db import create_pool, migrate
from atlas.humans import create_human, set_password

ADMIN_URL = os.environ.get("ATLAS_TEST_DATABASE_URL", "postgresql://atlas:atlas@127.0.0.1:55432/atlas")


async def seed(url: str) -> dict[str, str]:
    pool = await create_pool(url)
    try:
        await migrate(pool)
        human, _ = await create_human(pool, "owner")
        password = secrets.token_urlsafe(12)
        await set_password(pool, "owner", password)
        async with transaction(pool) as c:
            project = await create_project(c, "LF", "Looma Float", owner=human)
            await add_area(c, project, "orchestrator", None, ["orchestrator/**"])
            _, coordinator = await start_session(c, human, "coordinator", project="LF")
            basis = await propose_decision(c, coordinator, DecisionInput(title="Коммиты", question="Как писать коммиты?", choice="conventional commits"))
            await resolve_decision(c, coordinator, basis.ref, "accept", quote="да, conventional")
            rule = DocInput(slug="rules/commits", kind="rule", title="Коммиты", sections=[SectionInput(slug="format", heading="Формат", body="`type(scope): что сделано`")])
            await save_doc(c, coordinator, rule, basis=basis.ref)
            brief = TaskInput(
                title="Топологии движков",
                goal="Реплика движка на **нескольких** узлах.",
                work="Сделать раскладку рангов по узлам.",
                checks="Тесты оркестратора.",
                areas=["orchestrator"],
                steps=[StepInput(title="Договор"), StepInput(title="Раскладка")],
            )
            task = await save_task(c, coordinator, brief)
            await move_task(c, coordinator, task.ref, "ready")
        async with transaction(pool) as c:
            _, executor = await start_session(c, human, "executor", task_ref=task.ref)
            await update_step(c, executor, task.ref, 1, "done")
            report = ReportInput(done="Раскладка сделана.", checks="pytest зелёный", findings=[FindingInput(kind="question", text="Ранг 0 всегда на ведущем узле?")])
            await submit_report(c, executor, task.ref, report)
        async with transaction(pool) as c:
            _, reviewer = await start_session(c, human, "reviewer", task_ref=task.ref)
            review = ReviewInput(round=1, kind="code", verdict="changes", summary="Нет проверки пустой топологии.", fix_plan="Добавить проверку и тест.")
            await submit_review(c, reviewer, task.ref, review)
        async with transaction(pool) as c:
            await update_step(c, executor, task.ref, 2, "done")
            await submit_report(c, executor, task.ref, ReportInput(done="Проверка добавлена.", checks="новый тест зелёный"))
        async with transaction(pool) as c:
            _, reviewer = await start_session(c, human, "reviewer", task_ref=task.ref)
            await submit_review(c, reviewer, task.ref, ReviewInput(round=2, kind="code", verdict="accept", summary="Хорошо."))
            question = {"title": "Ведущий узел", "question": "Ранг 0 всегда на ведущем узле?", "choice": "да, ранг 0 на ведущем"}
            await triage(c, coordinator, "LF-F-1", "decision", payload=question)
        return {"name": "owner", "password": password}
    finally:
        await pool.close()


async def main(port: int, credentials_file: Path) -> None:
    name = f"atlas_e2e_{secrets.token_hex(4)}"
    admin = await asyncpg.connect(ADMIN_URL)
    # Базы прогонов, которые остановили без уборки.
    for row in await admin.fetch("SELECT datname FROM pg_database WHERE datname LIKE 'atlas\\_e2e\\_%'"):
        await admin.execute(f'DROP DATABASE "{row["datname"]}" WITH (FORCE)')
    await admin.execute(f'CREATE DATABASE "{name}"')
    url = ADMIN_URL.rsplit("/", 1)[0] + "/" + name
    try:
        credentials_file.parent.mkdir(parents=True, exist_ok=True)
        credentials_file.write_text(json.dumps(await seed(url)))
        app = create_app(Settings(database_url=url, cookie_secure=False, signup="open"))
        # uvicorn после остановки по сигналу повторяет сигнал прежнему обработчику;
        # пустой обработчик не даёт процессу завершиться раньше уборки ниже.
        signal.signal(signal.SIGTERM, lambda *_: None)
        await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")).serve()
    finally:
        credentials_file.unlink(missing_ok=True)
        await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
        await admin.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--credentials-file", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(main(args.port, args.credentials_file))
