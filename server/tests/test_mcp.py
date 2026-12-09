from __future__ import annotations

import asyncpg
import httpx2
import pytest

from atlas.core import transaction
from atlas.core.projects import create_project
from atlas.humans import create_human

from .conftest import RunningServer
from .mcp_fixtures import client, session_key


async def test_health(server: RunningServer) -> None:
    async with httpx2.AsyncClient() as http:
        response = await http.get(f"{server.url}/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.parametrize("key", [None, "atlas_wrong"])
async def test_mcp_requires_key(server: RunningServer, key: str | None) -> None:
    headers = {"Accept": "application/json, text/event-stream"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    async with httpx2.AsyncClient() as http:
        response = await http.post(
            f"{server.url}/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )

    assert response.status_code == 401


@pytest.mark.parametrize("mode", ["legacy", "auto"])
async def test_session_key_across_calls(server: RunningServer, pool: asyncpg.Pool, mode: str) -> None:
    """Ключ сессии работает и в протоколе без сессий транспорта, и в старом."""
    human, key = await create_human(pool, "owner")
    async with transaction(pool) as connection:
        await create_project(connection, "LF", "Looma Float", owner=human)

    async with client(server, key, mode) as mcp:
        started = await mcp.call_tool("start_session", {"role": "coordinator", "project": "LF"})
        assert not started.is_error, started
        session = session_key(started.content[0].text)
        result = await mcp.call_tool("search", {"session": session, "query": "веса"})

    assert not result.is_error, result
    assert "ничего не найдено" in result.content[0].text
