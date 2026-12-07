"""Приложение: HTTP API интерфейса и MCP для агентов в одном процессе."""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.routing import Route

from atlas.api import install as install_api
from atlas.config import Settings
from atlas.db import create_pool, migrate
from atlas.github import GitHub, GitHubAPI
from atlas.mcp_app import build_mcp, http_endpoint
from atlas.webhooks import router as webhooks

# Отличает процесс сервера: после перезапуска значение другое.
INSTANCE = secrets.token_hex(4)


def create_app(settings: Settings | None = None, github: GitHub | None = None) -> FastAPI:
    """`github` подменяет клиент GitHub в тестах."""
    settings = settings or Settings.from_env()
    mcp = build_mcp()
    mcp_endpoint = http_endpoint(mcp, settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        pool = await create_pool(settings.database_url)
        api = None if github else GitHubAPI(settings.github_tokens, settings.github_api)
        try:
            await migrate(pool)
            app.state.pool = pool
            app.state.github = github or api
            async with mcp.session_manager.run():
                yield
        finally:
            if api:
                await api.aclose()
            await pool.close()

    app = FastAPI(
        title="Atlas", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url="/api/openapi.json"
    )
    app.state.settings = settings
    app.include_router(webhooks)
    install_api(app)

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "instance": INSTANCE}

    app.router.routes.append(Route("/mcp", endpoint=mcp_endpoint))
    return app
