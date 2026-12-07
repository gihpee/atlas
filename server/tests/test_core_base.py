"""Ядро 1а: идентификаторы, права, номера, версии, связи, события, сессии."""

from __future__ import annotations

import asyncpg
import pytest

from atlas.core import transaction
from atlas.core.actor import Actor, Role
from atlas.core.errors import Conflict, Forbidden, Invalid, NotFound, SessionRequired
from atlas.core.refs import Kind, parse, parse_kind
from atlas.core.rights import RULES, Action, Scope, require
from atlas.core.sessions import resolve_session, start_session
from atlas.core.store import links_from, links_to, lock_version, next_number, record_event, set_links
from atlas.humans import create_human

from .core_fixtures import World


@pytest.mark.parametrize(
    ("text", "kind", "back"),
    [
        ("LF-42", Kind.TASK, "LF-42"),
        ("LF-D-7", Kind.DECISION, "LF-D-7"),
        ("LF-B-3", Kind.DEFERRED, "LF-B-3"),
        ("LF-F-118", Kind.FINDING, "LF-F-118"),
        ("concept/catalog", Kind.DOC, "concept/catalog"),
        ("concept/catalog#weights", Kind.SECTION, "concept/catalog#weights"),
        ("rules", Kind.DOC, "rules"),
    ],
)
def test_parse_ref(text: str, kind: Kind, back: str) -> None:
    ref = parse(text)
    assert ref.kind == kind
    assert str(ref) == back


@pytest.mark.parametrize("text", ["LF-0", "LF-X-1", "L-1", "Concept/Catalog", "a#", "LF-42#x", ""])
def test_parse_rejects(text: str) -> None:
    with pytest.raises(Invalid):
        parse(text)


def test_parse_kind() -> None:
    assert parse_kind("LF-D-7", Kind.DECISION).number == 7
    with pytest.raises(Invalid, match="нужен идентификатор вида: task"):
        parse_kind("LF-D-7", Kind.TASK)


def _actor(world: World, role: Role, task_number: int | None = None) -> Actor:
    return Actor(world.owner_human, world.project, role, 1, task_number)


async def test_rights_table(world: World) -> None:
    """Каждая клетка таблицы прав: разрешение и отказ."""
    for action, allowed in RULES.items():
        for role in Role:
            actor = _actor(world, role, task_number=5)
            scope = allowed.get(role)
            if scope == Scope.ANY:
                require(actor, action)
            elif scope == Scope.OWN_TASK:
                require(actor, action, task_number=5)
                with pytest.raises(Forbidden):
                    require(actor, action, task_number=6)
            elif scope == Scope.GRANT:
                require(actor, action, granted=True)
                with pytest.raises(Forbidden):
                    require(actor, action, granted=False)
            else:
                with pytest.raises(Forbidden):
                    require(actor, action, task_number=5, granted=True)


async def test_forbidden_message_names_the_way(world: World) -> None:
    with pytest.raises(Forbidden, match="находкой вида question"):
        require(_actor(world, Role.EXECUTOR, 5), Action.DECISION_PROPOSE)


async def test_numbers_per_project_and_kind(world: World) -> None:
    async with transaction(world.pool) as connection:
        assert await next_number(connection, world.project.id, Kind.TASK) == 1
        assert await next_number(connection, world.project.id, Kind.TASK) == 2
        assert await next_number(connection, world.project.id, Kind.DECISION) == 1


async def test_lock_version(world: World) -> None:
    async with transaction(world.pool) as connection:
        task_id = await connection.fetchval(
            "INSERT INTO tasks (project_id, number, title, goal, work, checks) VALUES ($1, 1, 't', 'g', 'w', 'c')"
            " RETURNING id",
            world.project.id,
        )
        assert await lock_version(connection, "tasks", task_id, 1, "LF-1") == 2
        with pytest.raises(Conflict) as conflict:
            await lock_version(connection, "tasks", task_id, 3, "LF-1")
        assert conflict.value.current_version == 1
        assert "get" in conflict.value.message
        with pytest.raises(Invalid, match="base_version"):
            await lock_version(connection, "tasks", task_id, None, "LF-1")
        with pytest.raises(NotFound):
            await lock_version(connection, "tasks", task_id + 100, 1, "LF-9")


async def test_links(world: World) -> None:
    async with transaction(world.pool) as connection:
        project_id = world.project.id
        await set_links(connection, project_id, "LF-1", "reads", [("concept/a", "зачем"), "concept/b"])
        assert await links_from(connection, project_id, "LF-1", "reads") == [("concept/a", "зачем"), ("concept/b", None)]
        await set_links(connection, project_id, "LF-1", "reads", ["concept/b"])
        assert await links_from(connection, project_id, "LF-1", "reads") == [("concept/b", None)]
        assert await links_to(connection, project_id, "concept/b", "reads") == ["LF-1"]
        with pytest.raises(Invalid, match="дважды"):
            await set_links(connection, project_id, "LF-1", "reads", ["concept/b", "concept/b"])


async def test_event_is_part_of_transaction(world: World) -> None:
    with pytest.raises(RuntimeError):
        async with transaction(world.pool) as connection:
            await record_event(connection, world.coordinator, "LF-1", "task.created")
            raise RuntimeError("rollback")
    count = await world.pool.fetchval("SELECT count(*) FROM events WHERE type = 'task.created'")
    assert count == 0

    async with transaction(world.pool) as connection:
        await record_event(connection, world.coordinator, "LF-1", "task.created", {"title": "т"})
    row = await world.pool.fetchrow("SELECT * FROM events WHERE type = 'task.created'")
    assert row["data"] == {"title": "т"}
    assert row["session_id"] == world.coordinator.session_id


async def test_coordinator_session(world: World) -> None:
    async with transaction(world.pool) as connection:
        actor = await resolve_session(connection, world.owner_human, world.coordinator_key)
    assert actor.role == Role.COORDINATOR
    assert actor.project == world.project
    assert actor.task_number is None


async def test_session_key_is_bound_to_human(world: World, pool: asyncpg.Pool) -> None:
    other, _ = await create_human(pool, "other")
    async with transaction(pool) as connection:
        with pytest.raises(SessionRequired, match="start_session"):
            await resolve_session(connection, other, world.coordinator_key)
        with pytest.raises(SessionRequired, match="start_session"):
            await resolve_session(connection, world.owner_human, None)


@pytest.mark.parametrize(
    ("role", "project", "task", "error"),
    [
        ("boss", "LF", None, "role"),
        ("coordinator", None, None, "project"),
        ("coordinator", "LF", "LF-1", "task"),
        ("executor", "LF", None, "task"),
        ("executor", None, "LF-D-1", "task"),
        ("coordinator", "XX", None, "XX"),
    ],
)
async def test_start_session_validation(
    world: World, role: str, project: str | None, task: str | None, error: str
) -> None:
    async with transaction(world.pool) as connection:
        with pytest.raises((Invalid, NotFound), match=error):
            await start_session(connection, world.owner_human, role, project=project, task_ref=task)
