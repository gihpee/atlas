"""Проекты, их репозитории и области кода."""

from __future__ import annotations

import re

from atlas.core.actor import Project
from atlas.core.errors import Invalid, NotFound
from atlas.core.refs import PROJECT_KEY
from atlas.core.store import Connection

_KEY = re.compile(rf"^{PROJECT_KEY}$")


def _project(row) -> Project:
    return Project(row["id"], row["key"], row["name"], row["context_budget"])


async def create_project(connection: Connection, key: str, name: str) -> Project:
    if not _KEY.match(key):
        raise Invalid("Ключ проекта — 2–10 заглавных латинских букв и цифр, начиная с буквы, например LF.")
    row = await connection.fetchrow(
        "INSERT INTO projects (key, name) VALUES ($1, $2) ON CONFLICT (key) DO NOTHING RETURNING *", key, name
    )
    if row is None:
        raise Invalid(f"Проект {key} уже есть.")
    return _project(row)


async def project_by_key(connection: Connection, key: str) -> Project:
    row = await connection.fetchrow("SELECT * FROM projects WHERE key = $1", key)
    if row is None:
        raise NotFound(f"Проекта {key} нет.")
    return _project(row)


async def list_projects(connection: Connection) -> list[Project]:
    return [_project(row) for row in await connection.fetch("SELECT * FROM projects ORDER BY key")]


_GITHUB_URL = re.compile(r"^(?:https?://github\.com/|git@github\.com:)([\w.-]+/[\w.-]+?)(?:\.git)?/?$")


def github_full_name(url: str) -> str | None:
    """owner/name из адреса репозитория на GitHub."""
    match = _GITHUB_URL.match(url.strip())
    return match.group(1) if match else None


async def add_repo(connection: Connection, project: Project, name: str, url: str, default_branch: str = "main") -> None:
    await connection.execute(
        "INSERT INTO project_repos (project_id, name, url, default_branch, full_name) VALUES ($1, $2, $3, $4, $5)"
        " ON CONFLICT (project_id, name) DO UPDATE"
        " SET url = excluded.url, default_branch = excluded.default_branch, full_name = excluded.full_name",
        project.id,
        name,
        url,
        default_branch,
        github_full_name(url),
    )


async def add_area(connection: Connection, project: Project, name: str, repo: str | None, paths: list[str]) -> None:
    await connection.execute(
        "INSERT INTO project_areas (project_id, name, repo, paths) VALUES ($1, $2, $3, $4)"
        " ON CONFLICT (project_id, name) DO UPDATE SET repo = excluded.repo, paths = excluded.paths",
        project.id,
        name,
        repo,
        paths,
    )


async def area_names(connection: Connection, project: Project) -> list[str]:
    rows = await connection.fetch("SELECT name FROM project_areas WHERE project_id = $1 ORDER BY name", project.id)
    return [row["name"] for row in rows]


async def area_lines(connection: Connection, project: Project) -> list[str]:
    """Области кода проекта строками `- имя: пути`, для пакета координатора."""
    rows = await connection.fetch(
        "SELECT name, repo, paths FROM project_areas WHERE project_id = $1 ORDER BY name", project.id
    )
    return [
        f"- {row['name']}: {', '.join(row['paths']) or 'пути не заданы'}" + (f" ({row['repo']})" if row["repo"] else "")
        for row in rows
    ]


async def check_areas(connection: Connection, project: Project, areas: list[str]) -> None:
    known = set(await area_names(connection, project))
    if unknown := [area for area in areas if area not in known]:
        listed = ", ".join(sorted(known)) or "в проекте областей нет"
        raise Invalid(f"Неизвестные области кода: {', '.join(unknown)}. Области проекта: {listed}.")
