"""Строка отказа в логе `atlas.mcp`: по ней разбирают отказы в правах и непонятные тексты ошибок."""

from __future__ import annotations

import logging

import asyncpg
import pytest

from atlas.core import transaction
from atlas.core.projects import create_project
from atlas.humans import create_human

from .conftest import RunningServer
from .mcp_fixtures import Agent, client

BRIEF = {
    "title": "Лог отказов",
    "goal": "Строка на каждый отказ",
    "work": "Писать в atlas.mcp",
    "checks": "caplog",
    "steps": [{"title": "Шаг"}],
}


def bare(message: str) -> str:
    """Клиент MCP добавляет к тексту ошибки приставку; в логе её нет."""
    return message.partition(": ")[2]


def refusals(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "atlas.mcp" and r.levelno == logging.WARNING]


async def access_key(pool: asyncpg.Pool) -> str:
    human, key = await create_human(pool, "Анна")
    async with transaction(pool) as connection:
        await create_project(connection, "LF", "Looma Float", owner=human)
    return key


async def test_forbidden_conflict_and_success(
    server: RunningServer, pool: asyncpg.Pool, caplog: pytest.LogCaptureFixture
) -> None:
    key = await access_key(pool)
    caplog.set_level(logging.INFO, logger="atlas.mcp")
    async with client(server, key) as c1, client(server, key) as c2:
        coordinator, executor = Agent(c1), Agent(c2)
        await coordinator.start(role="coordinator", project="LF")
        await coordinator.call("save_task", task=BRIEF)
        await coordinator.call("move_task", id="LF-1", status="ready")
        await executor.start(role="executor", task="LF-1")
        assert refusals(caplog) == []

        message = await executor.error("save_task", task=BRIEF, id="LF-1", base_version=1)
        conflict = await coordinator.error("save_task", task=BRIEF, id="LF-1", base_version=7)

    forbidden_line, conflict_line = refusals(caplog)
    assert forbidden_line == f"refused op=save_task human=Анна role=executor code=forbidden error={bare(message)}"
    assert conflict_line == f"refused op=save_task human=Анна role=coordinator code=conflict error={bare(conflict)}"
    assert "текущая версия 1" in conflict_line


async def test_no_session(server: RunningServer, pool: asyncpg.Pool, caplog: pytest.LogCaptureFixture) -> None:
    key = await access_key(pool)
    caplog.set_level(logging.INFO, logger="atlas.mcp")
    async with client(server, key) as c:
        agent = Agent(c)
        missing = await agent.error("get", session="", id="LF-1")
        unknown = await agent.error("get", session="s_unknown_session_key_0123456789", id="LF-1")
        started = await agent.error("start_session", role="executor", task="LF-9")

    lines = refusals(caplog)
    assert lines == [
        f"refused op=get human=Анна role=- code=session_required error={bare(missing)}",
        f"refused op=get human=Анна role=- code=session_required error={bare(unknown)}",
        f"refused op=start_session human=Анна role=- code=not_found error={bare(started)}",
    ]


async def test_line_has_no_keys_and_one_row(
    server: RunningServer, pool: asyncpg.Pool, caplog: pytest.LogCaptureFixture
) -> None:
    key = await access_key(pool)
    caplog.set_level(logging.DEBUG, logger="atlas.mcp")
    secret = "s_" + "A" * 22
    async with client(server, key) as c:
        agent = Agent(c)
        await agent.start(role="coordinator", project="LF")
        session = agent.session
        await agent.error("get", id="LF-9")
        await agent.error("get", session=secret, id=f"LF-1\n{secret}")

    text = "\n".join(r.getMessage() for r in caplog.records if r.name == "atlas.mcp")
    assert key not in text
    assert session and session not in text
    assert secret not in text
    assert all("\n" not in line for line in refusals(caplog))
