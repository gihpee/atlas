"""Приложение: HTTP API интерфейса и MCP для агентов в одном процессе."""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.routing import Route

from atlas.config import Settings
from atlas.db import create_pool, migrate
from atlas.mcp_app import build_mcp, http_endpoint

# Отличает процесс сервера: после перезапуска значение другое.
INSTANCE = secrets.token_hex(4)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    mcp = build_mcp()
    mcp_endpoint = http_endpoint(mcp, settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        pool = await create_pool(settings.database_url)
        try:
            await migrate(pool)
            app.state.pool = pool
            async with mcp.session_manager.run():
                yield
        finally:
            await pool.close()

    app = FastAPI(title="Atlas", lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "instance": INSTANCE}

    app.router.routes.append(Route("/mcp", endpoint=mcp_endpoint))
    return app
