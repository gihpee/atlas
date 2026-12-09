"""Участники проекта и приглашения (DESIGN.md, раздел 14.4)."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel

from atlas.core.actor import Actor, Project, Role
from atlas.core.errors import Forbidden, Invalid, NotFound
from atlas.core.projects import check_key_free, lock_human
from atlas.core.store import Connection, record_event
from atlas.humans import Human, key_digest

MemberRole = Literal["owner", "member"]
INVITE_PREFIX = "inv_"
INVITE_DAYS = 7
INVITES_PER_DAY = 20


class MemberView(BaseModel):
    name: str
    role: MemberRole
    added_at: datetime


class InviteView(BaseModel):
    id: int
    role: MemberRole
    created_by: str
    created_at: datetime
    expires_at: datetime


class InvitePreview(BaseModel):
    project_key: str
    project_name: str
    role: MemberRole
    invited_by: str


def _actor(human: Human, project: Project) -> Actor:
    return Actor(human, project, Role.OWNER)


async def list_members(connection: Connection, project: Project) -> list[MemberView]:
    rows = await connection.fetch(
        "SELECT h.name, m.role, m.added_at FROM project_members m JOIN humans h ON h.id = m.human_id"
        " WHERE m.project_id = $1 ORDER BY m.role DESC, m.added_at, h.name",
        project.id,
    )
    return [MemberView(name=row["name"], role=row["role"], added_at=row["added_at"]) for row in rows]


async def _member(connection: Connection, project: Project, name: str):
    """Строка участия по имени человека, под блокировкой участников проекта."""
    rows = await connection.fetch(
        "SELECT m.human_id, m.role, h.name FROM project_members m JOIN humans h ON h.id = m.human_id"
        " WHERE m.project_id = $1 ORDER BY m.human_id FOR UPDATE OF m",
        project.id,
    )
    member = next((row for row in rows if row["name"] == name), None)
    if member is None:
        raise NotFound(f"{name} не участник проекта {project.key}.")
    owners = sum(1 for row in rows if row["role"] == "owner")
    return member, owners


async def add_member(connection: Connection, project: Project, human: Human, role: MemberRole) -> None:
    """Добавляет человека в проект; для приглашения и CLI."""
    await lock_human(connection, human)
    exists = await connection.fetchval(
        "SELECT EXISTS (SELECT 1 FROM project_members WHERE project_id = $1 AND human_id = $2)", project.id, human.id
    )
    if exists:
        raise Invalid(f"{human.name} уже участник проекта {project.key}.")
    await check_key_free(connection, human, project.key)
    await connection.execute(
        "INSERT INTO project_members (project_id, human_id, role) VALUES ($1, $2, $3)", project.id, human.id, role
    )
    await record_event(connection, _actor(human, project), project.key, "member.joined", {"name": human.name, "role": role})


async def set_role(connection: Connection, actor: Human, project: Project, name: str, role: MemberRole) -> None:
    member, owners = await _member(connection, project, name)
    if member["role"] == role:
        return
    if member["role"] == "owner" and owners == 1:
        raise Invalid("Это последний владелец проекта: сначала сделать владельцем другого участника.")
    await connection.execute(
        "UPDATE project_members SET role = $3 WHERE project_id = $1 AND human_id = $2", project.id, member["human_id"], role
    )
    await record_event(connection, _actor(actor, project), project.key, "member.role_changed", {"name": name, "role": role})


async def remove_member(connection: Connection, actor: Human, project: Project, name: str, actor_is_owner: bool) -> None:
    """Владелец убирает любого участника, участник — только себя."""
    if name != actor.name and not actor_is_owner:
        raise Forbidden("Убрать другого участника может только владелец проекта.")
    member, owners = await _member(connection, project, name)
    if member["role"] == "owner" and owners == 1:
        raise Invalid("Это последний владелец проекта: сначала сделать владельцем другого участника.")
    await connection.execute(
        "DELETE FROM project_members WHERE project_id = $1 AND human_id = $2", project.id, member["human_id"]
    )
    await record_event(connection, _actor(actor, project), project.key, "member.removed", {"name": name})


# Приглашения


async def create_invite(connection: Connection, actor: Human, project: Project, role: MemberRole) -> tuple[InviteView, str]:
    """Одноразовая ссылка на 7 дней; токен показывается один раз."""
    recent = await connection.fetchval(
        "SELECT count(*) FROM invites WHERE created_by = $1 AND created_at > now() - interval '1 day'", actor.id
    )
    if recent >= INVITES_PER_DAY:
        raise Invalid(f"Не больше {INVITES_PER_DAY} приглашений в сутки: повторить завтра.")
    token = INVITE_PREFIX + secrets.token_urlsafe(24)
    row = await connection.fetchrow(
        "INSERT INTO invites (project_id, token_hash, role, created_by, expires_at)"
        " VALUES ($1, $2, $3, $4, now() + $5::interval) RETURNING id, role, created_at, expires_at",
        project.id,
        key_digest(token),
        role,
        actor.id,
        timedelta(days=INVITE_DAYS),
    )
    view = InviteView(
        id=row["id"], role=row["role"], created_by=actor.name, created_at=row["created_at"], expires_at=row["expires_at"]
    )
    return view, token


async def list_invites(connection: Connection, project: Project) -> list[InviteView]:
    rows = await connection.fetch(
        "SELECT i.id, i.role, h.name, i.created_at, i.expires_at FROM invites i JOIN humans h ON h.id = i.created_by"
        " WHERE i.project_id = $1 AND i.used_at IS NULL AND i.revoked_at IS NULL AND i.expires_at > now()"
        " ORDER BY i.created_at DESC",
        project.id,
    )
    return [
        InviteView(id=r["id"], role=r["role"], created_by=r["name"], created_at=r["created_at"], expires_at=r["expires_at"])
        for r in rows
    ]


async def revoke_invite(connection: Connection, project: Project, invite_id: int) -> None:
    revoked = await connection.fetchval(
        "UPDATE invites SET revoked_at = now() WHERE id = $1 AND project_id = $2 AND used_at IS NULL"
        " AND revoked_at IS NULL RETURNING id",
        invite_id,
        project.id,
    )
    if revoked is None:
        raise NotFound("Такого неиспользованного приглашения нет.")


_INVALID_INVITE = "Приглашение не найдено, уже использовано, отозвано или истекло: попросить у владельца проекта новое."


async def _invite(connection: Connection, token: str, lock: bool = False):
    row = await connection.fetchrow(
        "SELECT i.id, i.role, p.id AS project_id, p.key, p.name AS project_name, p.context_budget, h.name AS invited_by"
        " FROM invites i JOIN projects p ON p.id = i.project_id JOIN humans h ON h.id = i.created_by"
        " WHERE i.token_hash = $1 AND i.used_at IS NULL AND i.revoked_at IS NULL AND i.expires_at > now()"
        + (" FOR UPDATE OF i" if lock else ""),
        key_digest(token.strip()),
    )
    if row is None:
        raise NotFound(_INVALID_INVITE)
    return row


async def preview_invite(connection: Connection, token: str) -> InvitePreview:
    row = await _invite(connection, token)
    return InvitePreview(project_key=row["key"], project_name=row["project_name"], role=row["role"], invited_by=row["invited_by"])


async def valid_invite(connection: Connection, token: str) -> None:
    """Проверка приглашения при регистрации в режиме invite."""
    await _invite(connection, token)


async def accept_invite(connection: Connection, human: Human, token: str) -> Project:
    row = await _invite(connection, token, lock=True)
    project = Project(row["project_id"], row["key"], row["project_name"], row["context_budget"])
    await add_member(connection, project, human, row["role"])
    await connection.execute("UPDATE invites SET used_by = $2, used_at = now() WHERE id = $1", row["id"], human.id)
    return project
