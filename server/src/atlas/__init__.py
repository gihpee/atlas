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

    add_project = commands.add_parser("add-project", help="завести проект")
    add_project.add_argument("key", help="ключ, например LF")
    add_project.add_argument("name")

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
    elif args.command == "add-project":
        print(asyncio.run(_with_pool(_add_project, args.key, args.name)))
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


async def _add_project(pool, key: str, name: str) -> str:
    from atlas.core import transaction
    from atlas.core.projects import create_project

    async with transaction(pool) as connection:
        project = await create_project(connection, key, name)
    return f"project {project.key}: {project.name}"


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
