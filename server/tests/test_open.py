"""Открытый сервис: регистрация, ключи, проекты, участники и изоляция в API и MCP (DESIGN.md, раздел 14)."""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager

import asyncpg
import httpx2
import pytest

from atlas import build_parser
from atlas.humans import KEYS_PER_HOUR, human_by_password, set_password

from .conftest import RunningServer
from .mcp_fixtures import Agent, client
from .web_fixtures import PASSWORD, register

BRIEF = {"title": "Раскладка", "goal": "g", "work": "w", "checks": "c"}


@contextmanager
def signup(server: RunningServer, mode: str) -> Iterator[None]:
    settings = server.app.state.settings
    server.app.state.settings = dataclasses.replace(settings, signup=mode)
    try:
        yield
    finally:
        server.app.state.settings = settings


@asynccontextmanager
async def person(server: RunningServer, name: str, **extra) -> AsyncIterator[httpx2.AsyncClient]:
    async with httpx2.AsyncClient(base_url=server.url) as http:
        await register(http, name, **extra)
        yield http


async def project(http: httpx2.AsyncClient, key: str = "LF", name: str = "Looma Float") -> None:
    response = await http.post("/api/projects", json={"key": key, "name": name})
    assert response.status_code == 200, response.text
    assert response.json() == {"key": key, "name": name, "role": "owner"}


async def mcp_key(http: httpx2.AsyncClient, name: str = "ноутбук") -> str:
    response = await http.post("/api/keys", json={"name": name})
    assert response.status_code == 200, response.text
    return response.json()["secret"]


async def invite(http: httpx2.AsyncClient, key: str = "LF", role: str = "member") -> str:
    response = await http.post(f"/api/projects/{key}/invites", json={"role": role})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def error(response: httpx2.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]


# Регистрация и вход


async def test_register_and_login(server: RunningServer, pool: asyncpg.Pool) -> None:
    async with httpx2.AsyncClient(base_url=server.url) as http:
        assert (await http.get("/api/auth")).json() == {"signup": "open"}
        response = await register(http, "Alice")
        assert response.json() == {"human": "alice", "projects": []}
        stored = await pool.fetchval("SELECT password_hash FROM humans WHERE name = 'alice'")
        assert stored.startswith("scrypt$") and PASSWORD not in stored

        taken = await http.post("/api/register", json={"name": "ALICE", "password": PASSWORD})
        assert error(taken) == (400, "invalid") and "занято" in taken.json()["message"]
        for name, password in (("a", PASSWORD), ("алиса", PASSWORD), ("bob", "short")):
            bad = await http.post("/api/register", json={"name": name, "password": password})
            assert error(bad) == (400, "invalid"), (name, bad.text)
    assert await human_by_password(pool, "alice", PASSWORD) is not None
    assert await human_by_password(pool, "alice", PASSWORD + "x") is None


async def test_signup_modes(server: RunningServer) -> None:
    async with httpx2.AsyncClient(base_url=server.url) as http:
        with signup(server, "off"):
            assert (await http.get("/api/auth")).json() == {"signup": "off"}
            closed = await http.post("/api/register", json={"name": "alice", "password": PASSWORD})
            assert error(closed) == (403, "forbidden")

    async with person(server, "owner") as owner:
        await project(owner)
        token = await invite(owner)
        with signup(server, "invite"):
            async with httpx2.AsyncClient(base_url=server.url) as http:
                bare = await http.post("/api/register", json={"name": "bob", "password": PASSWORD})
                assert error(bare) == (403, "forbidden")
                forged = await http.post("/api/register", json={"name": "bob", "password": PASSWORD, "invite": "inv_x"})
                assert error(forged) == (404, "not_found")
                assert (await http.post("/api/login", json={"name": "bob", "password": PASSWORD})).status_code == 401

                preview = (await http.post("/api/invites/preview", json={"token": token})).json()
                assert preview == {"project_key": "LF", "project_name": "Looma Float", "role": "member", "invited_by": "owner"}
                joined = await register(http, "bob", invite=token)
                assert joined.json()["projects"] == [{"key": "LF", "name": "Looma Float", "role": "member"}]


async def test_login_rate_limit_by_name(server: RunningServer) -> None:
    async with person(server, "alice") as http:
        for _ in range(10):
            assert (await http.post("/api/login", json={"name": "alice", "password": "wrong-guess"})).status_code == 401
        blocked = await http.post("/api/login", json={"name": "alice", "password": PASSWORD})
        assert error(blocked) == (429, "rate_limited")


async def test_password_change_and_logout_everywhere(server: RunningServer, pool: asyncpg.Pool) -> None:
    async with person(server, "alice") as first, httpx2.AsyncClient(base_url=server.url) as second:
        assert (await second.post("/api/login", json={"name": "alice", "password": PASSWORD})).status_code == 200

        wrong = await first.post("/api/password", json={"current": "nope-nope", "new": "new password"})
        assert error(wrong) == (400, "invalid")
        assert (await first.post("/api/password", json={"current": PASSWORD, "new": "new password"})).status_code == 204
        assert (await first.get("/api/me")).status_code == 200
        assert (await second.get("/api/me")).status_code == 401

        assert (await second.post("/api/login", json={"name": "alice", "password": "new password"})).status_code == 200
        assert (await first.post("/api/logout-all")).status_code == 204
        assert (await first.get("/api/me")).status_code == 401
        assert (await second.get("/api/me")).status_code == 401

    # Пароль из CLI тоже закрывает веб-сессии.
    async with httpx2.AsyncClient(base_url=server.url) as http:
        assert (await http.post("/api/login", json={"name": "alice", "password": "new password"})).status_code == 200
        await set_password(pool, "alice", "cli password")
        assert (await http.get("/api/me")).status_code == 401


# Ключи для Claude Code


async def test_keys(server: RunningServer, pool: asyncpg.Pool) -> None:
    async with person(server, "alice") as alice, person(server, "bob") as bob:
        await project(alice)
        secret = await mcp_key(alice, "ноутбук")
        assert secret.startswith("atlas_")
        listed = (await alice.get("/api/keys")).json()
        assert [k["name"] for k in listed] == ["ноутбук"] and secret not in str(listed)
        assert secret not in str(await pool.fetch("SELECT * FROM access_keys"))

        async with client(server, secret) as mcp:
            await Agent(mcp).start(role="coordinator", project="LF")
        assert (await alice.get("/api/keys")).json()[0]["last_used_at"] is not None

        key_id = listed[0]["id"]
        assert error(await bob.delete(f"/api/keys/{key_id}")) == (404, "not_found")
        assert (await alice.delete(f"/api/keys/{key_id}")).status_code == 204
        assert (await alice.get("/api/keys")).json() == []
        async with httpx2.AsyncClient() as http:
            refused = await http.post(f"{server.url}/mcp", headers={"Authorization": f"Bearer {secret}"}, json={})
            assert refused.status_code == 401

        for number in range(KEYS_PER_HOUR - 1):
            await mcp_key(alice, f"машина {number}")
        limited = await alice.post("/api/keys", json={"name": "ещё одна"})
        assert error(limited) == (400, "invalid") and "в час" in limited.json()["message"]


# Проекты и изоляция


async def test_project_keys_are_per_person(server: RunningServer) -> None:
    async with person(server, "alice") as alice, person(server, "bob") as bob:
        await project(alice, "LF", "Looma Float")
        twice = await alice.post("/api/projects", json={"key": "LF", "name": "Ещё один"})
        assert error(twice) == (400, "invalid")
        # Тот же ключ у другого человека — его собственный проект: про чужой LF ничего не известно.
        await project(bob, "LF", "Другой проект")
        assert (await bob.get("/api/me")).json()["projects"] == [{"key": "LF", "name": "Другой проект", "role": "owner"}]
        bad = await alice.post("/api/projects", json={"key": "1x", "name": "x"})
        assert error(bad) == (400, "invalid")


async def test_api_isolation(server: RunningServer) -> None:
    """Человек B не видит и не трогает проект A через /api."""
    async with person(server, "alice") as alice, person(server, "bob") as bob:
        await project(alice, "LF")
        secret = await mcp_key(alice)
        async with client(server, secret) as mcp:
            coordinator = Agent(mcp)
            await coordinator.start(role="coordinator", project="LF")
            await coordinator.call("propose_decision", decision={"title": "Кэш", "question": "Нужен?", "choice": "да"})

        reads = ["board", "tasks/1", "decisions", "decisions/1", "docs", "journal/months", "deferred", "settings"]
        for path in reads:
            response = await bob.get(f"/api/projects/LF/{path}")
            assert error(response) == (404, "not_found"), path
            assert response.json()["message"] == "Проекта LF нет.", path
        assert (await bob.get("/api/projects/LF/search", params={"q": "кэш"})).status_code == 404
        assert (await bob.get("/api/projects/LF/journal", params={"month": "2026-12"})).status_code == 404

        writes = [
            ("post", "decisions/1/resolve", {"outcome": "accept", "base_version": 1}),
            ("post", "invites", {"role": "owner"}),
            ("put", "members/bob", {"role": "owner"}),
            ("delete", "members/alice", None),
            ("put", "areas/web", {"paths": ["web/**"]}),
            ("delete", "areas/web", None),
        ]
        for method, path, body in writes:
            kwargs = {"json": body} if body is not None else {}
            response = await getattr(bob, method)(f"/api/projects/LF/{path}", **kwargs)
            assert error(response) == (404, "not_found"), path

        decision = (await alice.get("/api/projects/LF/decisions/1")).json()
        assert decision["status"] == "proposed"
        settings = (await alice.get("/api/projects/LF/settings")).json()
        assert [m["name"] for m in settings["members"]] == ["alice"] and settings["areas"] == []


async def test_mcp_isolation(server: RunningServer) -> None:
    """Человек B не открывает сессию в проекте A и не пользуется её ключом сессии."""
    async with person(server, "alice") as alice, person(server, "bob") as bob:
        await project(alice, "LF")
        alice_key, bob_key = await mcp_key(alice), await mcp_key(bob)
        async with client(server, alice_key) as mcp:
            coordinator = Agent(mcp)
            await coordinator.start(role="coordinator", project="LF")
            await coordinator.call("save_task", task=BRIEF)
            await coordinator.call("move_task", id="LF-1", status="ready")

        async with client(server, bob_key) as mcp:
            stranger = Agent(mcp)
            for arguments in (
                {"role": "coordinator", "project": "LF"},
                {"role": "executor", "task": "LF-1"},
                {"role": "reviewer", "task": "LF-1"},
            ):
                assert "Проекта LF нет" in await stranger.error("start_session", **arguments)
            assert "Ключ сессии не найден" in await stranger.error("get", session=coordinator.session, id="LF-1")

            # Свой проект с тем же ключом — отдельный мир.
            await project(bob, "LF", "Свой")
            await stranger.start(role="coordinator", project="LF")
            assert "Задачи LF-1 нет" in await stranger.error("get", id="LF-1")
            assert "«Свой»" in stranger.pack


async def test_members_and_invites(server: RunningServer) -> None:
    async with person(server, "alice") as alice, person(server, "bob") as bob:
        await project(alice, "LF")
        alice_key, bob_key = await mcp_key(alice), await mcp_key(bob)
        async with client(server, alice_key) as mcp:
            owner = Agent(mcp)
            await owner.start(role="coordinator", project="LF")
            await owner.call("propose_decision", decision={"title": "Кэш", "question": "Нужен?", "choice": "да"})

        token = await invite(alice)
        assert [i["role"] for i in (await alice.get("/api/projects/LF/settings")).json()["invites"]] == ["member"]
        joined = await bob.post("/api/invites/accept", json={"token": token})
        assert joined.json() == {"key": "LF", "name": "Looma Float", "role": "member"}
        assert error(await bob.post("/api/invites/accept", json={"token": token})) == (404, "not_found")
        assert (await alice.get("/api/projects/LF/settings")).json()["invites"] == []

        # Участник читает, но не фиксирует решения и не меняет настройки.
        assert (await bob.get("/api/projects/LF/board")).status_code == 200
        settings = (await bob.get("/api/projects/LF/settings")).json()
        assert settings["role"] == "member" and settings["invites"] == []
        assert [(m["name"], m["role"]) for m in settings["members"]] == [("alice", "owner"), ("bob", "member")]
        resolve = await bob.post("/api/projects/LF/decisions/1/resolve", json={"outcome": "accept", "base_version": 1})
        assert error(resolve) == (403, "forbidden")
        for method, path, body in (
            ("post", "invites", {"role": "member"}),
            ("put", "members/bob", {"role": "owner"}),
            ("put", "areas/web", {"paths": ["web/**"]}),
            ("delete", "members/alice", None),
        ):
            kwargs = {"json": body} if body is not None else {}
            assert error(await getattr(bob, method)(f"/api/projects/LF/{path}", **kwargs)) == (403, "forbidden"), path

        async with client(server, bob_key) as mcp:
            member = Agent(mcp)
            await member.start(role="coordinator", project="LF")
            refused = await member.error("resolve_decision", id="LF-D-1", outcome="accept", quote="да")
            assert "только владелец проекта" in refused
            await member.call("propose_decision", decision={"title": "Логи", "question": "Где?", "choice": "в базе"})

            # Владелец убирает участника — открытая сессия перестаёт работать.
            assert (await alice.delete("/api/projects/LF/members/bob")).status_code == 204
            assert "Ключ сессии не найден" in await member.error("get", id="LF-1")
            assert "Проекта LF нет" in await member.error("start_session", role="coordinator", project="LF")
        assert (await bob.get("/api/projects/LF/board")).status_code == 404

        # Последнего владельца не убрать и не понизить; отозванное приглашение не принимается.
        last = await alice.put("/api/projects/LF/members/alice", json={"role": "member"})
        assert error(last) == (400, "invalid")
        assert error(await alice.delete("/api/projects/LF/members/alice")) == (400, "invalid")
        revoked = await invite(alice, role="owner")
        invite_id = (await alice.get("/api/projects/LF/settings")).json()["invites"][0]["id"]
        assert (await alice.delete(f"/api/projects/LF/invites/{invite_id}")).status_code == 204
        assert error(await bob.post("/api/invites/accept", json={"token": revoked})) == (404, "not_found")

        # Владелец из приглашения фиксирует решения; участник выходит сам.
        await bob.post("/api/invites/accept", json={"token": await invite(alice, role="owner")})
        response = await bob.post("/api/projects/LF/decisions/1/resolve", json={"outcome": "accept", "base_version": 1})
        assert response.status_code == 200, response.text
        assert (await alice.put("/api/projects/LF/members/alice", json={"role": "member"})).status_code == 200
        assert (await alice.delete("/api/projects/LF/members/alice")).status_code == 204
        assert (await alice.get("/api/projects/LF/board")).status_code == 404


async def test_invite_into_clashing_key(server: RunningServer) -> None:
    async with person(server, "alice") as alice, person(server, "bob") as bob:
        await project(alice, "LF")
        await project(bob, "LF", "Свой")
        clash = await bob.post("/api/invites/accept", json={"token": await invite(alice)})
        assert error(clash) == (400, "invalid") and "LF" in clash.json()["message"]


async def test_areas(server: RunningServer) -> None:
    async with person(server, "alice") as alice:
        await project(alice, "LF")
        saved = await alice.put("/api/projects/LF/areas/web", json={"paths": ["web/**", " "]})
        assert saved.json()["areas"] == [{"name": "web", "repo": None, "paths": ["web/**"]}]
        for name, body in (("Web", {"paths": ["x"]}), ("web", {"paths": []}), ("web", {"repo": "nope", "paths": ["x"]})):
            assert error(await alice.put(f"/api/projects/LF/areas/{name}", json=body)) == (400, "invalid")
        assert (await alice.delete("/api/projects/LF/areas/web")).status_code == 204
        assert error(await alice.delete("/api/projects/LF/areas/web")) == (404, "not_found")


def test_cli_arguments() -> None:
    parser = build_parser()
    assert parser.parse_args(["set-password", "boss"]).name == "boss"
    args = parser.parse_args(["add-project", "LF", "Looma Float", "--owner", "boss"])
    assert (args.key, args.owner) == ("LF", "boss")
    args = parser.parse_args(["add-member", "LF", "anna", "--role", "owner"])
    assert (args.project, args.human, args.role) == ("LF", "anna", "owner")
    with pytest.raises(SystemExit):
        parser.parse_args(["add-member", "LF", "anna", "--role", "admin"])
