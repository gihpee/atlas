"""Сервер MCP для агентов.

Этап 0: одна операция `whoami` и проверка ключа доступа.
`whoami` показывает, как клиент держит соединение:
версию протокола и заголовок `Mcp-Session-Id`, если он есть.
"""

from __future__ import annotations

import logging
import secrets
from collections import Counter

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from atlas.config import Settings
from atlas.humans import Human, human_by_key

log = logging.getLogger("atlas.mcp")

# Отличает процесс сервера: после перезапуска значение другое.
INSTANCE = secrets.token_hex(4)

INSTRUCTIONS = (
    "Atlas хранит задачи, решения, отложенные вопросы и документацию проекта. "
    "Операции Atlas — единственный способ читать и менять это состояние."
)


def build_mcp() -> MCPServer:
    mcp = MCPServer(name="atlas", instructions=INSTRUCTIONS)
    calls: Counter[str] = Counter()

    @mcp.tool()
    async def whoami(ctx: Context) -> dict[str, str | int | None]:
        """Возвращает человека, от имени которого работает сессия, и сведения о соединении с Atlas."""
        human = current_human(ctx)
        headers = ctx.headers or {}
        session_id = headers.get("mcp-session-id")
        if session_id:
            calls[session_id] += 1
        log.info(
            "whoami human=%s protocol=%s mcp_session=%s instance=%s",
            human.name,
            ctx.protocol_version,
            session_id,
            INSTANCE,
        )
        return {
            "human": human.name,
            "protocol_version": ctx.protocol_version,
            "mcp_session_id": session_id,
            "calls_in_mcp_session": calls[session_id] if session_id else None,
            "server_instance": INSTANCE,
        }

    return mcp


def http_endpoint(mcp: MCPServer, settings: Settings) -> ASGIApp:
    """Конечная точка `/mcp`: проверка ключа, затем транспорт Streamable HTTP.

    Вызывается до запуска приложения: создаёт менеджер сессий транспорта,
    который потом запускается в lifespan (`mcp.session_manager.run()`).
    """
    mcp.streamable_http_app(
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=list(settings.allowed_hosts),
            allowed_origins=list(settings.allowed_origins),
        ),
    )
    return KeyGuard(StreamableHTTPASGIApp(mcp.session_manager))


class KeyGuard:
    """Пропускает к MCP только запросы с действующим ключом доступа.

    Найденный человек кладётся в состояние запроса (`scope["state"]["human"]`),
    откуда его берут операции через `current_human`.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        authorization = Headers(scope=scope).get("authorization", "")
        scheme, _, key = authorization.partition(" ")
        human = None
        if scheme.lower() == "bearer" and key.strip():
            human = await human_by_key(scope["app"].state.pool, key.strip())
        if human is None:
            response = JSONResponse(
                {"error": "unauthorized", "message": "Нужен заголовок Authorization: Bearer <ключ Atlas>."},
                status_code=401,
            )
            await response(scope, receive, send)
            return
        scope.setdefault("state", {})["human"] = human
        await self.app(scope, receive, send)


def current_human(ctx: Context) -> Human:
    request = ctx.request_context.request
    human = request.state.human if request is not None else None
    if not isinstance(human, Human):
        raise RuntimeError("request reached a tool without passing KeyGuard")
    return human
