from __future__ import annotations

import asyncpg
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from atlas.humans import create_human

from .conftest import RunningServer


def _client(server: RunningServer, key: str, mode: str) -> Client:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {key}"})
    return Client(streamable_http_client(f"{server.url}/mcp", http_client=http), mode=mode)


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
async def test_whoami(server: RunningServer, pool: asyncpg.Pool, mode: str) -> None:
    _, key = await create_human(pool, "owner")

    async with _client(server, key, mode) as client:
        result = await client.call_tool("whoami", {})

    assert not result.is_error, result
    data = result.structured_content
    assert data["human"] == "owner"
    if mode == "legacy":
        assert data["mcp_session_id"]
    else:
        assert data["mcp_session_id"] is None
