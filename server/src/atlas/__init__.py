"""Atlas: задачи, решения и документация проекта для ИИ-агентов."""

from __future__ import annotations

import argparse
import asyncio
import logging


def main() -> None:
    parser = argparse.ArgumentParser(prog="atlas")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="запустить сервис")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)

    commands.add_parser("migrate", help="применить миграции")

    add_human = commands.add_parser("add-human", help="завести человека и выдать ему ключ доступа")
    add_human.add_argument("name")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    if args.command == "serve":
        import uvicorn

        from atlas.app import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port)
    elif args.command == "migrate":
        print("\n".join(asyncio.run(_migrate())) or "nothing to apply")
    elif args.command == "add-human":
        name, key = asyncio.run(_add_human(args.name))
        print(f"human: {name}\nkey:   {key}\nThe key is shown once.")


async def _migrate() -> list[str]:
    from atlas.config import Settings
    from atlas.db import create_pool, migrate

    pool = await create_pool(Settings.from_env().database_url)
    try:
        return await migrate(pool)
    finally:
        await pool.close()


async def _add_human(name: str) -> tuple[str, str]:
    from atlas.config import Settings
    from atlas.db import create_pool, migrate
    from atlas.humans import create_human

    pool = await create_pool(Settings.from_env().database_url)
    try:
        await migrate(pool)
        human, key = await create_human(pool, name)
        return human.name, key
    finally:
        await pool.close()
