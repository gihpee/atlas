"""Коммиты, их связь с задачами и выкатки (DESIGN.md, раздел 9)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from atlas.core.actor import Actor, Project, Role
from atlas.core.errors import Invalid, NotFound
from atlas.core.refs import Kind, parse_kind, task
from atlas.core.rights import Action, require
from atlas.core.store import Connection, record_event
from atlas.core.tasks import CLOSED, set_status, task_row
from atlas.github import GitHub
from atlas.humans import Human

TRAILER = "atlas-task"
SYSTEM_GITHUB = "GitHub"

# Трейлеры, которые ставит сам git: блок с ними считается трейлерами, даже если в нём есть другие строки.
_GIT_TRAILERS = ("signed-off-by", "(cherry picked from commit ")
_TRAILER_LINE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9-]*)[ \t]*:[ \t]*(.*)$")
_SHA = re.compile(r"^[0-9a-f]{7,40}$")
_ENV = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class CommitView(BaseModel):
    repo: str
    sha: str
    subject: str
    author: str | None
    url: str | None
    committed_at: datetime | None
    tasks: list[str]
    envs: list[str]

    @property
    def short(self) -> str:
        return f"{self.repo}@{self.sha[:10]}"


class DeployResult(BaseModel):
    repo: str
    sha: str
    env: str
    included: list[str]
    deployed_tasks: list[str]
    waiting_tasks: dict[str, list[str]]


# Трейлеры


def parse_trailers(message: str) -> list[tuple[str, str]]:
    """Трейлеры из абзацев-трейлеров в конце сообщения.

    Абзац считается блоком трейлеров по правилам `git interpret-trailers`: все его строки —
    трейлеры или их продолжения, либо трейлеров не меньше четверти и среди них есть трейлер самого git.
    В отличие от git, читается не только последний абзац, а все такие абзацы подряд с конца:
    агенты часто пишут `Atlas-Task` отдельным абзацем перед `Co-Authored-By`.
    Первый абзац — заголовок коммита, трейлеров в нём нет.
    """
    paragraphs = [p for p in re.split(r"\n[ \t]*\n", message.replace("\r\n", "\n").strip()) if p.strip()]
    found: list[tuple[str, str]] = []
    for paragraph in reversed(paragraphs[1:]):
        block = _trailer_block(paragraph)
        if block is None:
            break
        found = block + found
    return found


def _trailer_block(paragraph: str) -> list[tuple[str, str]] | None:
    """Трейлеры абзаца или None, если абзац не блок трейлеров."""
    trailers: list[list[str]] = []
    other = 0
    git_made = False
    for line in paragraph.split("\n"):
        if line[:1] in (" ", "\t") and trailers:
            trailers[-1][1] += " " + line.strip()
            continue
        lowered = line.lower()
        if lowered.startswith(_GIT_TRAILERS[1]):
            git_made = True
            continue
        if match := _TRAILER_LINE.match(line):
            trailers.append([match.group(1), match.group(2).strip()])
            git_made = git_made or match.group(1).lower() in _GIT_TRAILERS
        else:
            other += 1
    total = len(trailers) + other
    if not trailers or (other and not (git_made and len(trailers) * 4 >= total)):
        return None
    return [(key, value) for key, value in trailers]


def trailer_tasks(message: str, project_key: str) -> list[str]:
    """Задачи проекта из трейлеров `Atlas-Task`; в одном трейлере можно перечислить через запятую."""
    refs: list[str] = []
    for key, value in parse_trailers(message):
        if key.lower() != TRAILER:
            continue
        for part in re.split(r"[,\s]+", value):
            if re.fullmatch(rf"{project_key}-[1-9][0-9]*", part) and part not in refs:
                refs.append(part)
    return refs


# Приём вебхука


async def system_human(connection: Connection, name: str = SYSTEM_GITHUB) -> Human:
    row = await connection.fetchrow(
        "INSERT INTO humans (name, system) VALUES ($1, true)"
        " ON CONFLICT (name) DO UPDATE SET system = humans.system RETURNING id, name, system",
        name,
    )
    if not row["system"]:
        raise RuntimeError(f"human {name} exists and is not a system author")
    return Human(row["id"], row["name"])


async def receive_push(connection: Connection, payload: dict[str, Any], delivery: str | None) -> dict[str, Any]:
    """Записывает коммиты из вебхука push и связывает их с задачами по трейлерам."""
    full_name = (payload.get("repository") or {}).get("full_name")
    if delivery:
        fresh = await connection.fetchval(
            "INSERT INTO webhook_deliveries (id, event, repository) VALUES ($1, 'push', $2)"
            " ON CONFLICT (id) DO NOTHING RETURNING id",
            delivery,
            full_name,
        )
        if fresh is None:
            return {"status": "duplicate"}
    repos = await connection.fetch(
        "SELECT r.id, r.name, p.id AS project_id, p.key, p.name AS project_name, p.context_budget"
        " FROM project_repos r JOIN projects p ON p.id = r.project_id WHERE lower(r.full_name) = lower($1)",
        full_name or "",
    )
    if not repos:
        return {"status": "unknown_repository", "repository": full_name}

    ref = payload.get("ref") or ""
    branch = ref.removeprefix("refs/heads/") if ref.startswith("refs/heads/") else None
    human = await system_human(connection)
    result: dict[str, Any] = {"status": "ok", "commits": 0, "linked": []}
    for repo in repos:
        project = Project(repo["project_id"], repo["key"], repo["project_name"], repo["context_budget"])
        actor = Actor(human, project, Role.OWNER)
        for item in payload.get("commits") or []:
            commit_id, created = await _store_commit(
                connection,
                repo["id"],
                sha=item["id"],
                message=item.get("message") or "",
                author=(item.get("author") or {}).get("name"),
                url=item.get("url"),
                committed_at=_time(item.get("timestamp")),
                branch=branch,
            )
            result["commits"] += int(created)
            for task_ref in trailer_tasks(item.get("message") or "", project.key):
                if await _link(connection, actor, commit_id, repo["name"], item["id"], task_ref, "trailer"):
                    result["linked"].append(f"{repo['name']}@{item['id'][:10]} → {task_ref}")
    return result


def _time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


async def _store_commit(
    connection: Connection,
    repo_id: int,
    sha: str,
    message: str,
    author: str | None,
    url: str | None,
    committed_at: datetime | None,
    branch: str | None,
) -> tuple[int, bool]:
    row = await connection.fetchrow(
        "INSERT INTO commits (repo_id, sha, message, author, url, committed_at, branch)"
        " VALUES ($1, $2, $3, $4, $5, $6, $7) ON CONFLICT (repo_id, sha) DO NOTHING RETURNING id",
        repo_id,
        sha,
        message,
        author,
        url,
        committed_at,
        branch,
    )
    if row is not None:
        return row["id"], True
    return await connection.fetchval("SELECT id FROM commits WHERE repo_id = $1 AND sha = $2", repo_id, sha), False


async def _link(
    connection: Connection, actor: Actor, commit_id: int, repo: str, sha: str, task_ref: str, source: str
) -> bool:
    number = parse_kind(task_ref, Kind.TASK).number
    task_id = await connection.fetchval(
        "SELECT id FROM tasks WHERE project_id = $1 AND number = $2", actor.project.id, number
    )
    if task_id is None:
        if source == "manual":
            raise NotFound(f"Задачи {task_ref} нет.")
        return False
    linked = await connection.fetchval(
        "INSERT INTO commit_tasks (commit_id, task_id, source, human_id, session_id) VALUES ($1, $2, $3, $4, $5)"
        " ON CONFLICT DO NOTHING RETURNING task_id",
        commit_id,
        task_id,
        source,
        actor.human.id,
        actor.session_id,
    )
    if linked is not None:
        await record_event(connection, actor, task_ref, "commit.linked", {"repo": repo, "sha": sha, "source": source})
    return linked is not None


# Операции координатора


async def _repo(connection: Connection, project: Project, name: str):
    row = await connection.fetchrow("SELECT * FROM project_repos WHERE project_id = $1 AND name = $2", project.id, name)
    if row is None:
        names = await connection.fetch("SELECT name FROM project_repos WHERE project_id = $1 ORDER BY name", project.id)
        listed = ", ".join(r["name"] for r in names) or "в проекте репозиториев нет"
        raise NotFound(f"Репозитория {name} нет. Репозитории проекта: {listed}.")
    if not row["full_name"]:
        raise Invalid(f"У репозитория {name} не указан адрес на GitHub.")
    return row


def _check_sha(sha: str) -> str:
    sha = sha.strip().lower()
    if not _SHA.match(sha):
        raise Invalid(f"«{sha}» — не sha коммита: нужно 7–40 шестнадцатеричных символов.")
    return sha


async def link_commit(
    connection: Connection, actor: Actor, task_ref: str, repo: str, sha: str, github: GitHub
) -> CommitView:
    """Связывает коммит без трейлера с задачей. Коммит, который не приходил вебхуком, читается из GitHub."""
    require(actor, Action.GIT_EDIT)
    project = actor.project
    ref = parse_kind(task_ref, Kind.TASK)
    if ref.project != project.key:
        raise Invalid(f"{ref} не из проекта {project.key}.")
    row = await _repo(connection, project, repo)
    sha = _check_sha(sha)
    commit = await connection.fetchrow(
        "SELECT id, sha FROM commits WHERE repo_id = $1 AND sha LIKE $2 || '%'", row["id"], sha
    )
    if commit is None:
        data = await github.commit(row["full_name"], sha)
        commit_id, _ = await _store_commit(
            connection, row["id"], data.sha, data.message, data.author, data.url, data.committed_at, None
        )
        full_sha = data.sha
    else:
        commit_id, full_sha = commit["id"], commit["sha"]
    if not await _link(connection, actor, commit_id, repo, full_sha, str(ref), "manual"):
        raise Invalid(f"Коммит {repo}@{full_sha[:10]} уже связан с {ref}.")
    return (await _commits(connection, project, "c.id = $2", commit_id))[0]


async def record_deploy(
    connection: Connection, actor: Actor, repo: str, sha: str, env: str, github: GitHub
) -> DeployResult:
    """Записывает выкатку `sha` репозитория на окружение `env`.

    Связанные коммиты незакрытых задач проверяются на вхождение в `sha` через GitHub.
    Сданная задача переходит в deployed, когда все её коммиты во всех репозиториях вошли в выкатки на `env`.
    """
    require(actor, Action.GIT_EDIT)
    project = actor.project
    env = env.strip().lower()
    if not _ENV.match(env):
        raise Invalid(f"«{env}» — не имя окружения: строчные латинские буквы, цифры, - и _, например staging.")
    row = await _repo(connection, project, repo)
    head = (await github.commit(row["full_name"], _check_sha(sha))).sha
    deploy_id = await connection.fetchval(
        "INSERT INTO deploys (repo_id, sha, env, human_id, session_id) VALUES ($1, $2, $3, $4, $5) RETURNING id",
        row["id"],
        head,
        env,
        actor.human.id,
        actor.session_id,
    )
    candidates = await connection.fetch(
        "SELECT DISTINCT c.id, c.sha FROM commits c"
        " JOIN commit_tasks ct ON ct.commit_id = c.id JOIN tasks t ON t.id = ct.task_id"
        " WHERE c.repo_id = $1 AND t.status <> ALL($2::text[])"
        " AND NOT EXISTS (SELECT 1 FROM commit_envs e WHERE e.commit_id = c.id AND e.env = $3)",
        row["id"],
        list(CLOSED),
        env,
    )
    included = []
    for commit in candidates:
        if commit["sha"] == head or await github.contains(row["full_name"], head, commit["sha"]):
            await connection.execute(
                "INSERT INTO commit_envs (commit_id, env, deploy_id) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING",
                commit["id"],
                env,
                deploy_id,
            )
            included.append(commit["sha"])
    await record_event(
        connection, actor, project.key, "deploy.recorded", {"repo": repo, "sha": head, "env": env, "included": len(included)}
    )

    deployed, waiting = [], {}
    tasks_rows = await connection.fetch(
        "SELECT DISTINCT t.* FROM tasks t JOIN commit_tasks ct ON ct.task_id = t.id JOIN commits c ON c.id = ct.commit_id"
        " WHERE c.repo_id = $1 AND t.status = 'submitted' ORDER BY t.number",
        row["id"],
    )
    for task_row_ in tasks_rows:
        ref = task(project.key, task_row_["number"])
        pending = await connection.fetch(
            "SELECT r.name, c.sha FROM commit_tasks ct JOIN commits c ON c.id = ct.commit_id"
            " JOIN project_repos r ON r.id = c.repo_id WHERE ct.task_id = $1"
            " AND NOT EXISTS (SELECT 1 FROM commit_envs e WHERE e.commit_id = c.id AND e.env = $2) ORDER BY r.name, c.id",
            task_row_["id"],
            env,
        )
        if pending:
            waiting[ref] = [f"{p['name']}@{p['sha'][:10]}" for p in pending]
            continue
        await set_status(connection, actor, task_row_, ref, "deployed")
        deployed.append(ref)
    return DeployResult(
        repo=repo,
        sha=head,
        env=env,
        included=[f"{repo}@{sha_[:10]}" for sha_ in included],
        deployed_tasks=deployed,
        waiting_tasks=waiting,
    )


# Чтение


async def _commits(connection: Connection, project: Project, where: str, *args: Any, limit: int | None = None) -> list[CommitView]:
    rows = await connection.fetch(
        "SELECT c.*, r.name AS repo,"
        " coalesce((SELECT array_agg(t.number ORDER BY t.number) FROM commit_tasks ct JOIN tasks t ON t.id = ct.task_id"
        "  WHERE ct.commit_id = c.id), '{}') AS task_numbers,"
        " coalesce((SELECT array_agg(e.env ORDER BY e.env) FROM commit_envs e WHERE e.commit_id = c.id), '{}') AS envs"
        " FROM commits c JOIN project_repos r ON r.id = c.repo_id"
        f" WHERE r.project_id = $1 AND {where} ORDER BY c.committed_at NULLS LAST, c.id"
        + (f" LIMIT {int(limit)}" if limit else ""),
        project.id,
        *args,
    )
    return [
        CommitView(
            repo=row["repo"],
            sha=row["sha"],
            subject=row["message"].split("\n", 1)[0],
            author=row["author"],
            url=row["url"],
            committed_at=row["committed_at"],
            tasks=[task(project.key, number) for number in row["task_numbers"]],
            envs=list(row["envs"]),
        )
        for row in rows
    ]


async def task_commits(connection: Connection, project: Project, task_ref: str) -> list[CommitView]:
    row = await task_row(connection, project, parse_kind(task_ref, Kind.TASK).number)
    return await _commits(
        connection, project, "EXISTS (SELECT 1 FROM commit_tasks ct WHERE ct.commit_id = c.id AND ct.task_id = $2)", row["id"]
    )


async def unlinked_commits(
    connection: Connection, project: Project, since: datetime | None = None, limit: int = 30
) -> list[CommitView]:
    return await _commits(
        connection,
        project,
        "NOT EXISTS (SELECT 1 FROM commit_tasks ct WHERE ct.commit_id = c.id)"
        " AND ($2::timestamptz IS NULL OR c.received_at > $2)",
        since,
        limit=limit,
    )


def commit_line(commit: CommitView, with_tasks: bool = False) -> str:
    line = f"- {commit.short} {commit.subject}"
    details = [part for part in (commit.author, f"{commit.committed_at:%Y-%m-%d}" if commit.committed_at else None) if part]
    if details:
        line += f" ({', '.join(details)})"
    if with_tasks and commit.tasks:
        line += f" → {', '.join(commit.tasks)}"
    if commit.envs:
        line += f" [выкачен: {', '.join(commit.envs)}]"
    return line
