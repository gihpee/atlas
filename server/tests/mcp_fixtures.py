"""Клиент MCP для тестов."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from .conftest import RunningServer


def session_key(pack: str) -> str:
    match = re.search(r"^Ключ сессии: (s_\S+)$", pack, re.MULTILINE)
    assert match, pack[:500]
    return match.group(1)


def client(server: RunningServer, key: str, mode: str = "auto") -> Client:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {key}"})
    return Client(streamable_http_client(f"{server.url}/mcp", http_client=http), mode=mode)


class Agent:
    """Сессия агента поверх клиента MCP."""

    def __init__(self, client: Client) -> None:
        self.client = client
        self.session: str | None = None
        self.pack = ""

    async def start(self, **arguments: Any) -> str:
        self.pack = await self.text("start_session", **arguments)
        self.session = session_key(self.pack)
        return self.pack

    async def raw(self, tool: str, **arguments: Any):
        if self.session and tool != "start_session" and "session" not in arguments:
            arguments["session"] = self.session
        return await self.client.call_tool(tool, arguments)

    async def text(self, tool: str, **arguments: Any) -> str:
        result = await self.raw(tool, **arguments)
        assert not result.is_error, result.content[0].text
        return result.content[0].text

    async def call(self, tool: str, **arguments: Any) -> dict[str, Any]:
        return json.loads(await self.text(tool, **arguments))

    async def error(self, tool: str, **arguments: Any) -> str:
        result = await self.raw(tool, **arguments)
        assert result.is_error, result.content[0].text
        return result.content[0].text
