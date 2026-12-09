"""Проекты, их репозитории и области кода."""

from __future__ import annotations

import re

from atlas.core.actor import Project
from atlas.core.errors import Invalid, NotFound
from atlas.core.refs import PROJECT_KEY
from atlas.core.store import Connection
from atlas.humans import Human

_KEY = re.compile(rf"^{PROJECT_KEY}$")


def _project(row) -> Project:
    return Project(row["id"], row["key"], row["name"], row["context_budget"])


PROJECTS_PER_DAY = 10


async def lock_human(connection: Connection, human: Human) -> None:
    """Блокировка на человека до конца транзакции: ключи его проектов проверяются без гонки."""
    await connection.execute("SELECT pg_advisory_xact_lock(2, $1::int)", human.id)


async def check_key_free(connection: Connection, human: Human, key: str) -> None:
    """Ключ проекта уникален среди проектов одного человека (DESIGN.md, раздел 14.5)."""
    taken = await connection.fetchval(
        "SELECT EXISTS (SELECT 1 FROM projects p JOIN project_members m ON m.project_id = p.id"
        " WHERE m.human_id = $1 AND p.key = $2)",
        human.id,
        key,
    )
    if taken:
        raise Invalid(f"У {human.name} уже есть проект с ключом {key}: ключи проектов одного человека не повторяются.")


async def create_project(connection: Connection, key: str, name: str, owner: Human | None = None) -> Project:
    """Заводит проект; `owner` становится его владельцем.

    Без `owner` проект заводит CLI, участников ему добавляет `atlas add-member`.
    """
    if not _KEY.match(key):
        raise Invalid("Ключ проекта — 2–10 заглавных латинских букв и цифр, начиная с буквы, например LF.")
    name = name.strip()
    if not 1 <= len(name) <= 100:
        raise Invalid("Название проекта — от 1 до 100 символов.")
    if owner is not None:
        await lock_human(connection, owner)
        await check_key_free(connection, owner, key)
    elif await connection.fetchval("SELECT EXISTS (SELECT 1 FROM projects WHERE key = $1)", key):
        # Проект без владельца потом находят CLI по ключу: повтор сделал бы ключ неоднозначным.
        raise Invalid(f"Проект {key} уже есть.")
    row = await connection.fetchrow(
        "INSERT INTO projects (key, name, created_by) VALUES ($1, $2, $3) RETURNING *", key, name, owner and owner.id
    )
    if owner is not None:
        await connection.execute(
            "INSERT INTO project_members (project_id, human_id, role) VALUES ($1, $2, 'owner')", row["id"], owner.id
        )
    return _project(row)


async def check_project_quota(connection: Connection, human: Human) -> None:
    recent = await connection.fetchval(
        "SELECT count(*) FROM projects WHERE created_by = $1 AND created_at > now() - interval '1 day'", human.id
    )
    if recent >= PROJECTS_PER_DAY:
        raise Invalid(f"Не больше {PROJECTS_PER_DAY} новых проектов в сутки: повторить завтра.")


async def project_for(connection: Connection, human: Human, key: str) -> tuple[Project, str]:
    """Проект с ключом `key` среди проектов человека и его роль в нём.

    Чужой проект и несуществующий не различаются: оба «нет».
    """
    row = await connection.fetchrow(
        "SELECT p.*, m.role FROM projects p JOIN project_members m ON m.project_id = p.id"
        " WHERE p.key = $1 AND m.human_id = $2",
        key,
        human.id,
    )
    if row is None:
        raise NotFound(f"Проекта {key} нет.")
    return _project(row), row["role"]


async def project_by_key(connection: Connection, key: str) -> Project:
    """Проект по ключу во всём сервисе: только для CLI администратора."""
    rows = await connection.fetch("SELECT * FROM projects WHERE key = $1 ORDER BY id", key)
    if not rows:
        raise NotFound(f"Проекта {key} нет.")
    if len(rows) > 1:
        raise Invalid(f"Проектов с ключом {key} несколько ({len(rows)}): у разных людей ключи могут совпадать.")
    return _project(rows[0])


async def list_projects(connection: Connection, human: Human) -> list[tuple[Project, str]]:
    rows = await connection.fetch(
        "SELECT p.*, m.role FROM projects p JOIN project_members m ON m.project_id = p.id"
        " WHERE m.human_id = $1 ORDER BY p.key",
        human.id,
    )
    return [(_project(row), row["role"]) for row in rows]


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


_AREA = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


async def save_area(connection: Connection, project: Project, name: str, repo: str | None, paths: list[str]) -> None:
    """Область кода из настроек проекта: с проверкой полей."""
    if not _AREA.match(name) or len(name) > 64:
        raise Invalid("Имя области — строчные латинские буквы, цифры, «-» и «_», например orchestrator.")
    paths = [path.strip() for path in paths if path.strip()]
    if not paths:
        raise Invalid("У области нужен хотя бы один путь, например orchestrator/**.")
    if repo:
        known = await connection.fetchval(
            "SELECT EXISTS (SELECT 1 FROM project_repos WHERE project_id = $1 AND name = $2)", project.id, repo
        )
        if not known:
            raise Invalid(f"Репозитория {repo} в проекте нет.")
    await add_area(connection, project, name, repo or None, paths)


async def remove_area(connection: Connection, project: Project, name: str) -> None:
    removed = await connection.fetchval(
        "DELETE FROM project_areas WHERE project_id = $1 AND name = $2 RETURNING id", project.id, name
    )
    if removed is None:
        raise NotFound(f"Области {name} нет.")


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
