"""Тесты идут против настоящего Postgres.

`ATLAS_TEST_DATABASE_URL` указывает на базу, из которой создаётся отдельная база на прогон;
по умолчанию — Postgres из `compose.yaml` в корне репозитория.
"""

from __future__ import annotations

import asyncio
import os
import secrets
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import asyncpg
import pytest
import uvicorn

from atlas.app import create_app
from atlas.config import Settings
from atlas.db import create_pool, migrate

from .github_fake import WEBHOOK_SECRET, FakeGitHub

ADMIN_URL = os.environ.get("ATLAS_TEST_DATABASE_URL", "postgresql://atlas:atlas@127.0.0.1:55432/atlas")


@pytest.fixture(scope="session")
async def database_url() -> AsyncIterator[str]:
    name = f"atlas_test_{secrets.token_hex(4)}"
    admin = await asyncpg.connect(ADMIN_URL)
    await admin.execute(f'CREATE DATABASE "{name}"')
    try:
        yield ADMIN_URL.rsplit("/", 1)[0] + "/" + name
    finally:
        await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
        await admin.close()


@pytest.fixture(scope="session")
async def pool(database_url: str) -> AsyncIterator[asyncpg.Pool]:
    pool = await create_pool(database_url)
    await migrate(pool)
    yield pool
    await pool.close()


@pytest.fixture(autouse=True)
async def clean(pool: asyncpg.Pool) -> AsyncIterator[None]:
    from atlas.web_auth import reset_limits

    reset_limits()
    yield
    tables = await pool.fetch(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
    )
    if tables:
        names = ", ".join(f'"{row["tablename"]}"' for row in tables)
        await pool.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")


@dataclass(frozen=True)
class RunningServer:
    url: str
    github: FakeGitHub
    app: Any = None


@pytest.fixture(scope="session")
def session_github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def github(session_github: FakeGitHub) -> FakeGitHub:
    session_github.reset()
    return session_github


@pytest.fixture(scope="session")
async def server(database_url: str, session_github: FakeGitHub) -> AsyncIterator[RunningServer]:
    """Сервис на случайном порту, в том же цикле событий, что и тесты."""
    settings = Settings(
        database_url=database_url, github_webhook_secret=WEBHOOK_SECRET, cookie_secure=False, signup="open"
    )
    app = create_app(settings, github=session_github)
    instance = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    task = asyncio.create_task(instance.serve())
    while not instance.started:
        if task.done():
            task.result()
        await asyncio.sleep(0.01)
    port = instance.servers[0].sockets[0].getsockname()[1]
    yield RunningServer(url=f"http://127.0.0.1:{port}", github=session_github, app=app)
    instance.should_exit = True
    await task


@pytest.fixture
async def world(pool: asyncpg.Pool):
    from .core_fixtures import make_world

    return await make_world(pool)
