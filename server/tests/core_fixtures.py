"""Общие данные для тестов ядра: проект, люди, действующие лица."""

from __future__ import annotations

from dataclasses import dataclass

import asyncpg

from atlas.core import transaction
from atlas.core.actor import Actor, Project, Role
from atlas.core.projects import add_area, create_project
from atlas.core.sessions import start_session
from atlas.humans import Human, create_human


@dataclass
class World:
    pool: asyncpg.Pool
    project: Project
    owner_human: Human
    owner: Actor
    coordinator: Actor
    coordinator_key: str

    async def executor(self, task_ref: str) -> Actor:
        async with transaction(self.pool) as connection:
            _, actor = await start_session(connection, self.owner_human, "executor", task_ref=task_ref)
        return actor

    async def reviewer(self, task_ref: str) -> Actor:
        async with transaction(self.pool) as connection:
            _, actor = await start_session(connection, self.owner_human, "reviewer", task_ref=task_ref)
        return actor


async def make_world(pool: asyncpg.Pool) -> World:
    human, _ = await create_human(pool, "owner")
    async with transaction(pool) as connection:
        project = await create_project(connection, "LF", "Looma Float", owner=human)
        await add_area(connection, project, "orchestrator", "looma", ["orchestrator/**"])
        await add_area(connection, project, "web", "looma", ["web/**"])
        key, coordinator = await start_session(connection, human, "coordinator", project="LF")
    owner = Actor(human, project, Role.OWNER)
    return World(pool, project, human, owner, coordinator, key)
