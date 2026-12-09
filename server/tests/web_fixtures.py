"""Человек в вебе для тестов API: регистрация и участие в проекте."""

from __future__ import annotations

import asyncpg
import httpx2

from atlas.core import transaction
from atlas.core.actor import Project
from atlas.core.members import add_member
from atlas.humans import Human

PASSWORD = "correct horse"


async def register(http: httpx2.AsyncClient, name: str, password: str = PASSWORD, **extra) -> httpx2.Response:
    response = await http.post("/api/register", json={"name": name, "password": password, **extra})
    assert response.status_code == 200, response.text
    return response


async def join(pool: asyncpg.Pool, project: Project, name: str, role: str = "owner") -> Human:
    row = await pool.fetchrow("SELECT id, name FROM humans WHERE name = $1", name)
    human = Human(row["id"], row["name"])
    async with transaction(pool) as connection:
        await add_member(connection, project, human, role)
    return human
