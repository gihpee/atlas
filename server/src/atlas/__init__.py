"""Atlas: задачи, решения и документация проекта для ИИ-агентов."""

from __future__ import annotations

import argparse
import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="atlas")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="запустить сервис")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)

    commands.add_parser("migrate", help="применить миграции")

    add_human = commands.add_parser("add-human", help="завести человека и выдать ему ключ доступа")
    add_human.add_argument("name")

    reissue = commands.add_parser("reissue-key", help="выдать существующему человеку новый ключ доступа")
    reissue.add_argument("name")
    reissue.add_argument("--revoke-old", action="store_true", help="отозвать его прежние действующие ключи")

    set_password = commands.add_parser("set-password", help="поставить человеку пароль для входа в веб")
    set_password.add_argument("name")

    add_project = commands.add_parser("add-project", help="завести проект")
    add_project.add_argument("key", help="ключ, например LF")
    add_project.add_argument("name")
    add_project.add_argument("--owner", help="человек, который станет владельцем проекта")

    add_member = commands.add_parser("add-member", help="добавить человека в проект")
    add_member.add_argument("project")
    add_member.add_argument("human")
    add_member.add_argument("--role", choices=["owner", "member"], default="member")

    add_repo = commands.add_parser("add-repo", help="добавить репозиторий проекта или поменять его адрес")
    add_repo.add_argument("project")
    add_repo.add_argument("name", help="короткое имя, например looma")
    add_repo.add_argument("url", help="адрес на GitHub")
    add_repo.add_argument("--branch", default="main")

    add_area = commands.add_parser("add-area", help="добавить область кода проекта или поменять её пути")
    add_area.add_argument("project")
    add_area.add_argument("name", help="например orchestrator")
    add_area.add_argument("paths", nargs="+", help="пути в репозитории, например orchestrator/**")
    add_area.add_argument("--repo")

    commands.add_parser("openapi", help="напечатать схему OpenAPI интерфейса")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    from atlas.core.errors import AtlasError

    try:
        _run(args)
    except AtlasError as error:
        raise SystemExit(error.message) from None


def _run(args: argparse.Namespace) -> None:

    if args.command == "serve":
        import uvicorn

        from atlas.app import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port)
    elif args.command == "migrate":
        print("\n".join(asyncio.run(_with_pool(_migrate))) or "nothing to apply")
    elif args.command == "add-human":
        name, key = asyncio.run(_with_pool(_add_human, args.name))
        print(f"human: {name}\nkey:   {key}\nThe key is shown once.")
    elif args.command == "reissue-key":
        name, key, revoked = asyncio.run(_with_pool(_reissue_key, args.name, args.revoke_old))
        lines = [f"human: {name}", f"key:   {key}", "The key is shown once."]
        if args.revoke_old:
            lines.append(f"Revoked old keys: {revoked}.")
        print("\n".join(lines))
    elif args.command == "set-password":
        password = _read_password()
        print(asyncio.run(_with_pool(_set_password, args.name, password)))
    elif args.command == "add-project":
        print(asyncio.run(_with_pool(_add_project, args.key, args.name, args.owner)))
    elif args.command == "add-member":
        print(asyncio.run(_with_pool(_add_member, args.project, args.human, args.role)))
    elif args.command == "add-repo":
        print(asyncio.run(_with_pool(_add_repo, args.project, args.name, args.url, args.branch)))
    elif args.command == "openapi":
        import sys

        sys.stdout.write(openapi_json())
    elif args.command == "add-area":
        print(asyncio.run(_with_pool(_add_area, args.project, args.name, args.repo, args.paths)))


def openapi_json() -> str:
    """Схема API интерфейса; из неё генерируются типы TypeScript в web/."""
    import json

    from atlas.app import create_app
    from atlas.config import Settings

    schema = create_app(Settings(database_url="postgresql://unused")).openapi()
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


async def _with_pool(function: Callable[..., Awaitable[Any]], *args: Any) -> Any:
    from atlas.config import Settings
    from atlas.db import create_pool, migrate

    pool = await create_pool(Settings.from_env().database_url)
    try:
        if function is not _migrate:
            await migrate(pool)
        return await function(pool, *args)
    finally:
        await pool.close()


async def _migrate(pool) -> list[str]:
    from atlas.db import migrate

    return await migrate(pool)


async def _add_human(pool, name: str) -> tuple[str, str]:
    from atlas.humans import create_human

    human, key = await create_human(pool, name)
    return human.name, key


async def _reissue_key(pool, name: str, revoke_old: bool) -> tuple[str, str, int]:
    from atlas.humans import reissue_key

    human, key, revoked = await reissue_key(pool, name, revoke_old=revoke_old)
    return human.name, key, revoked


def _read_password() -> str:
    """Пароль с терминала дважды; без терминала — первая строка stdin."""
    import getpass
    import sys

    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Пароль: ")
    if getpass.getpass("Ещё раз: ") != first:
        raise SystemExit("Пароли не совпали.")
    return first


async def _set_password(pool, name: str, password: str) -> str:
    from atlas.humans import set_password

    human = await set_password(pool, name, password)
    return f"password set for {human.name}; their web sessions are closed"


async def _human(connection, name: str):
    from atlas.core.errors import NotFound
    from atlas.humans import Human

    row = await connection.fetchrow("SELECT id, name FROM humans WHERE name = $1 AND NOT system", name)
    if row is None:
        raise NotFound(f"Человека «{name}» нет. Завести: atlas add-human {name}.")
    return Human(row["id"], row["name"])


async def _add_project(pool, key: str, name: str, owner: str | None) -> str:
    from atlas.core import transaction
    from atlas.core.projects import create_project

    async with transaction(pool) as connection:
        human = await _human(connection, owner) if owner else None
        project = await create_project(connection, key, name, owner=human)
    who = f", owner {human.name}" if human else "; no members yet: atlas add-member"
    return f"project {project.key}: {project.name}{who}"


async def _add_member(pool, project_key: str, name: str, role: str) -> str:
    from atlas.core import transaction
    from atlas.core.members import add_member
    from atlas.core.projects import project_by_key

    async with transaction(pool) as connection:
        project = await project_by_key(connection, project_key)
        await add_member(connection, project, await _human(connection, name), role)
    return f"{name} is {role} of {project.key}"


async def _add_repo(pool, project_key: str, name: str, url: str, branch: str) -> str:
    from atlas.core import transaction
    from atlas.core.projects import add_repo, github_full_name, project_by_key

    async with transaction(pool) as connection:
        await add_repo(connection, await project_by_key(connection, project_key), name, url, branch)
    full_name = github_full_name(url)
    return f"repo {name}: {full_name or 'not a GitHub URL, webhooks will not match'}"


async def _add_area(pool, project_key: str, name: str, repo: str | None, paths: list[str]) -> str:
    from atlas.core import transaction
    from atlas.core.projects import add_area, project_by_key

    async with transaction(pool) as connection:
        await add_area(connection, await project_by_key(connection, project_key), name, repo, paths)
    return f"area {name}: {', '.join(paths)}"
