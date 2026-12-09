"""Проекты в вебе: новый проект, участники, приглашения, области кода (DESIGN.md, раздел 14.4).

Настройки меняет только владелец проекта; участник видит их и может выйти из проекта.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from atlas.core import transaction
from atlas.core.actor import Project
from atlas.core.errors import Forbidden
from atlas.core.members import (
    InvitePreview,
    InviteView,
    MemberRole,
    MemberView,
    accept_invite,
    create_invite,
    list_invites,
    list_members,
    preview_invite,
    remove_member,
    revoke_invite,
    set_role,
)
from atlas.core.projects import check_project_quota, create_project, project_for, remove_area, save_area
from atlas.core.store import Connection
from atlas.humans import Human
from atlas.web_auth import ProjectView, Viewer, pool_of

router = APIRouter(prefix="/api")


async def _owned(connection: Connection, human: Human, key: str) -> Project:
    project, role = await project_for(connection, human, key)
    if role != "owner":
        raise Forbidden(f"Настройки проекта {key} меняет только его владелец.")
    return project


class NewProject(BaseModel):
    key: str = Field(description="2–10 заглавных латинских букв и цифр, например LF; стоит в номерах задач LF-42.")
    name: str


@router.post("/projects")
async def new_project(data: NewProject, request: Request, human: Viewer) -> ProjectView:
    async with transaction(pool_of(request)) as connection:
        await check_project_quota(connection, human)
        project = await create_project(connection, data.key.strip().upper(), data.name, owner=human)
    return ProjectView(key=project.key, name=project.name, role="owner")


class AreaView(BaseModel):
    name: str
    repo: str | None
    paths: list[str]


class RepoView(BaseModel):
    name: str
    url: str
    default_branch: str


class ProjectSettings(BaseModel):
    key: str
    name: str
    role: MemberRole
    members: list[MemberView]
    invites: list[InviteView] = Field(description="Неиспользованные приглашения; видит только владелец.")
    areas: list[AreaView]
    repos: list[RepoView] = Field(description="Репозитории заводит администратор сервера (CLI), DESIGN.md, раздел 14.7.")


async def _settings(connection: Connection, human: Human, key: str) -> ProjectSettings:
    project, role = await project_for(connection, human, key)
    areas = await connection.fetch(
        "SELECT name, repo, paths FROM project_areas WHERE project_id = $1 ORDER BY name", project.id
    )
    repos = await connection.fetch(
        "SELECT name, url, default_branch FROM project_repos WHERE project_id = $1 ORDER BY name", project.id
    )
    return ProjectSettings(
        key=project.key,
        name=project.name,
        role=role,
        members=await list_members(connection, project),
        invites=await list_invites(connection, project) if role == "owner" else [],
        areas=[AreaView(name=r["name"], repo=r["repo"], paths=r["paths"]) for r in areas],
        repos=[RepoView(name=r["name"], url=r["url"], default_branch=r["default_branch"]) for r in repos],
    )


@router.get("/projects/{key}/settings")
async def project_settings(key: str, request: Request, human: Viewer) -> ProjectSettings:
    async with pool_of(request).acquire() as connection:
        return await _settings(connection, human, key)


class RoleInput(BaseModel):
    role: MemberRole


@router.put("/projects/{key}/members/{name}")
async def member_role(key: str, name: str, data: RoleInput, request: Request, human: Viewer) -> ProjectSettings:
    async with transaction(pool_of(request)) as connection:
        project = await _owned(connection, human, key)
        await set_role(connection, human, project, name, data.role)
        return await _settings(connection, human, key)


@router.delete("/projects/{key}/members/{name}", status_code=204)
async def member_remove(key: str, name: str, request: Request, human: Viewer) -> None:
    """Владелец убирает участника; участник выходит из проекта сам."""
    async with transaction(pool_of(request)) as connection:
        project, role = await project_for(connection, human, key)
        await remove_member(connection, human, project, name, role == "owner")


class InviteInput(BaseModel):
    role: MemberRole = "member"


class NewInvite(BaseModel):
    invite: InviteView
    token: str = Field(description="Токен ссылки #/invite/<токен>; показывается один раз.")


@router.post("/projects/{key}/invites")
async def new_invite(key: str, data: InviteInput, request: Request, human: Viewer) -> NewInvite:
    async with transaction(pool_of(request)) as connection:
        project = await _owned(connection, human, key)
        view, token = await create_invite(connection, human, project, data.role)
    return NewInvite(invite=view, token=token)


@router.delete("/projects/{key}/invites/{invite_id}", status_code=204)
async def invite_revoke(key: str, invite_id: int, request: Request, human: Viewer) -> None:
    async with transaction(pool_of(request)) as connection:
        await revoke_invite(connection, await _owned(connection, human, key), invite_id)


class AreaInput(BaseModel):
    repo: str | None = None
    paths: list[str] = Field(description="Пути в репозитории, например orchestrator/**.")


@router.put("/projects/{key}/areas/{name}")
async def area_save(key: str, name: str, data: AreaInput, request: Request, human: Viewer) -> ProjectSettings:
    async with transaction(pool_of(request)) as connection:
        await save_area(connection, await _owned(connection, human, key), name, data.repo, data.paths)
        return await _settings(connection, human, key)


@router.delete("/projects/{key}/areas/{name}", status_code=204)
async def area_remove(key: str, name: str, request: Request, human: Viewer) -> None:
    async with transaction(pool_of(request)) as connection:
        await remove_area(connection, await _owned(connection, human, key), name)


# Приглашение по ссылке. Токен идёт в теле запроса, а не в адресе: адреса попадают в журнал.


class TokenInput(BaseModel):
    token: str


@router.post("/invites/preview")
async def invite_preview(data: TokenInput, request: Request) -> InvitePreview:
    """Куда зовёт приглашение; без входа, чтобы показать его на странице регистрации."""
    async with pool_of(request).acquire() as connection:
        return await preview_invite(connection, data.token)


@router.post("/invites/accept")
async def invite_accept(data: TokenInput, request: Request, human: Viewer) -> ProjectView:
    async with transaction(pool_of(request)) as connection:
        project = await accept_invite(connection, human, data.token)
        _, role = await project_for(connection, human, project.key)
    return ProjectView(key=project.key, name=project.name, role=role)
