"""Сессии агентов и их ключи (DESIGN.md, раздел 4.10)."""

from __future__ import annotations

import secrets
from datetime import datetime

from atlas.core.actor import AGENT_ROLES, Actor, Project, Role
from atlas.core.errors import Invalid, NotFound, SessionRequired
from atlas.core.projects import project_for
from atlas.core.refs import Kind, parse_kind, task
from atlas.core.store import Connection, record_event
from atlas.humans import Human, key_digest

SESSION_PREFIX = "s_"

# В каких статусах задачи сессия может начаться и куда переводит задачу.
_EXECUTOR_STATUSES = {"ready": "in_progress", "in_progress": "in_progress"}
_REVIEWER_STATUSES = {"submitted", "deployed"}

START_HINT = (
    "Вызвать start_session: координатор — start_session(role='coordinator', project='<ключ>'), "
    "исполнитель — start_session(role='executor', task='<LF-42>'), "
    "проверяющий — start_session(role='reviewer', task='<LF-42>')."
)


async def start_session(
    connection: Connection, human: Human, role: str, project: str | None = None, task_ref: str | None = None
) -> tuple[str, Actor]:
    """Начинает сессию агента.

    Исполнитель на задаче в статусе `ready` переводит её в `in_progress`.
    Возвращает ключ сессии (показывается один раз) и действующее лицо.
    """
    try:
        agent_role = Role(role)
    except ValueError:
        agent_role = None
    if agent_role not in AGENT_ROLES:
        raise Invalid("role — одно из: coordinator, executor, reviewer.")

    number = None
    if agent_role == Role.COORDINATOR:
        if task_ref:
            raise Invalid("Координатор не привязан к задаче: task не указывается.")
        if not project:
            raise Invalid("Координатору нужен project — ключ проекта, например LF.")
        project_obj, member_role = await project_for(connection, human, project)
    else:
        if not task_ref:
            raise Invalid(f"Роли {agent_role.value} нужна task — задача, например LF-42.")
        ref = parse_kind(task_ref, Kind.TASK)
        if project and project != ref.project:
            raise Invalid(f"Задача {ref} не из проекта {project}.")
        project_obj, member_role = await project_for(connection, human, ref.project)
        number = ref.number

    key = SESSION_PREFIX + secrets.token_urlsafe(16)
    session_id = await connection.fetchval(
        "INSERT INTO sessions (project_id, human_id, role, task_number, key_hash) VALUES ($1, $2, $3, $4, $5)"
        " RETURNING id",
        project_obj.id,
        human.id,
        agent_role.value,
        number,
        key_digest(key),
    )
    actor = Actor(human, project_obj, agent_role, session_id, number, is_owner=member_role == "owner")

    if number is not None:
        await _join_task(connection, actor, number)
    entity = task(project_obj.key, number) if number is not None else project_obj.key
    await record_event(connection, actor, entity, "session.started", {"role": agent_role.value})
    return key, actor


async def _join_task(connection: Connection, actor: Actor, number: int) -> None:
    ref = task(actor.project.key, number)
    row = await connection.fetchrow(
        "SELECT id, status FROM tasks WHERE project_id = $1 AND number = $2 FOR UPDATE", actor.project.id, number
    )
    if row is None:
        raise NotFound(f"Задачи {ref} нет.")
    status = row["status"]
    if actor.role == Role.EXECUTOR:
        target = _EXECUTOR_STATUSES.get(status)
        if target is None:
            raise Invalid(
                f"Задача {ref} в статусе {status}: исполнитель начинает работу на задаче в статусе ready или in_progress."
            )
        if target != status:
            await connection.execute(
                "UPDATE tasks SET status = $2, updated_at = now() WHERE id = $1", row["id"], target
            )
            await record_event(connection, actor, ref, "task.status_changed", {"from": status, "to": target})
    elif status not in _REVIEWER_STATUSES:
        raise Invalid(f"Задача {ref} в статусе {status}: проверяющий начинает на задаче в статусе submitted или deployed.")


async def resolve_session(connection: Connection, human: Human, key: str | None) -> Actor:
    """Находит сессию по ключу и отмечает обращение.

    Сессия действует, пока человек участник проекта: убранный из проекта теряет и открытые сессии.
    """
    if not key:
        raise SessionRequired(f"Нужен параметр session — ключ сессии. {START_HINT}")
    row = await connection.fetchrow(
        "UPDATE sessions s SET last_seen_at = now() FROM projects p, project_members m"
        " WHERE p.id = s.project_id AND m.project_id = s.project_id AND m.human_id = s.human_id"
        " AND s.key_hash = $1 AND s.human_id = $2"
        " RETURNING s.id, s.role, s.task_number, p.id AS project_id, p.key, p.name, p.context_budget, m.role AS member_role",
        key_digest(key),
        human.id,
    )
    if row is None:
        raise SessionRequired(f"Ключ сессии не найден. {START_HINT}")
    project = Project(row["project_id"], row["key"], row["name"], row["context_budget"])
    return Actor(human, project, Role(row["role"]), row["id"], row["task_number"], is_owner=row["member_role"] == "owner")


async def previous_coordinator_seen(connection: Connection, actor: Actor) -> datetime | None:
    """Последнее обращение прошлой сессии координатора того же человека."""
    return await connection.fetchval(
        "SELECT max(last_seen_at) FROM sessions"
        " WHERE project_id = $1 AND human_id = $2 AND role = 'coordinator' AND id <> $3",
        actor.project.id,
        actor.human.id,
        actor.session_id or 0,
    )
