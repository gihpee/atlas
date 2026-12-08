"""Этап 4: трейлеры, вебхук push, связь коммитов с задачами, выкатка."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode

import httpx2
import pytest

from atlas.core import transaction
from atlas.core.context import build
from atlas.core.errors import Forbidden, Invalid, NotFound
from atlas.core.git import link_commit, parse_trailers, receive_push, record_deploy, trailer_tasks
from atlas.core.projects import add_repo
from atlas.core.tasks import ReportInput, ReviewInput, TaskInput, move_task, save_task, submit_report, submit_review
from atlas.webhooks import signature

from .conftest import RunningServer
from .core_fixtures import World
from .github_fake import WEBHOOK_SECRET, FakeGitHub

PUSH = json.loads((Path(__file__).parent / "fixtures/github/push.json").read_text())
SHA1, SHA2, SHA3 = (commit["id"] for commit in PUSH["commits"])


# Трейлеры


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("feat: x\n\nAtlas-Task: LF-42", ["LF-42"]),
        ("feat: x\n\nbody\n\nAtlas-Task: LF-1\natlas-task: LF-2, LF-3\nCo-Authored-By: C <c@x>", ["LF-1", "LF-2", "LF-3"]),
        ("feat: x\r\n\r\nAtlas-Task:LF-7\r\n", ["LF-7"]),
        ("Atlas-Task: LF-1", []),
        ("feat: x\n\nAtlas-Task: LF-1\nэто не трейлер", []),
        ("feat: x\n\nAtlas-Task: LF-1\nэто не трейлер\nSigned-off-by: A <a@x>", ["LF-1"]),
        ("feat: x\n\nAtlas-Task: LF-1\n\nпоследний абзац — текст", []),
        ("feat: x\n\nAtlas-Task: XX-1 LF-0 LF-5", ["LF-5"]),
        ("feat: x\n\nAtlas-Task: LF-1\n  LF-2", ["LF-1", "LF-2"]),
        # Отдельный абзац перед Co-Authored-By — так пишут агенты.
        ("feat: x\n\nbody\n\nAtlas-Task: LF-1\n\nCo-Authored-By: C <c@x>", ["LF-1"]),
        ("feat: x\n\nAtlas-Task: LF-1\n\nтекст\n\nCo-Authored-By: C <c@x>", []),
        ("Atlas-Task: LF-1\n\nCo-Authored-By: C <c@x>", []),
    ],
)
def test_trailers(message: str, expected: list[str]) -> None:
    assert trailer_tasks(message, "LF") == expected


def test_parse_trailers_keeps_order() -> None:
    message = "fix: y\n\nAtlas-Task: LF-1\nReviewed-by: B\n(cherry picked from commit abc)\nSigned-off-by: A"
    assert parse_trailers(message) == [("Atlas-Task", "LF-1"), ("Reviewed-by", "B"), ("Signed-off-by", "A")]


# Данные


async def run(world: World, function, *args, **kwargs):
    async with transaction(world.pool) as connection:
        return await function(connection, *args, **kwargs)


async def repos(world: World) -> None:
    async with transaction(world.pool) as connection:
        await add_repo(connection, world.project, "looma", "https://github.com/LoomaFloat/looma")
        await add_repo(connection, world.project, "web", "git@github.com:gihpee/looma-web.git")


async def submitted(world: World, title: str = "t") -> str:
    view = await run(world, save_task, world.coordinator, TaskInput(title=title, goal="g", work="w", checks="c"))
    await run(world, move_task, world.coordinator, view.ref, "ready")
    executor = await world.executor(view.ref)
    await run(world, submit_report, executor, view.ref, ReportInput(done="d", checks="c"))
    return view.ref


def payload(full_name: str, *commits: tuple[str, str]) -> dict:
    return {
        "ref": "refs/heads/main",
        "repository": {"full_name": full_name},
        "commits": [
            {"id": sha, "message": message, "timestamp": "2026-12-08T10:00:00Z", "author": {"name": "Owner"}}
            for sha, message in commits
        ],
    }


def sha(n: int) -> str:
    return hashlib.sha1(str(n).encode()).hexdigest()


# Вебхук


async def test_receive_recorded_push(world: World) -> None:
    await repos(world)
    first = await submitted(world)
    second = await submitted(world)

    result = await run(world, receive_push, PUSH, "delivery-1")
    assert result["commits"] == 3
    assert result["linked"] == [f"looma@{SHA1[:10]} → {first}", f"looma@{SHA2[:10]} → {first}", f"looma@{SHA2[:10]} → {second}"]
    assert await run(world, receive_push, PUSH, "delivery-1") == {"status": "duplicate"}

    again = await run(world, receive_push, PUSH, "delivery-2")
    assert (again["commits"], again["linked"]) == (0, [])
    unknown = await run(world, receive_push, {**PUSH, "repository": {"full_name": "other/repo"}}, "delivery-3")
    assert unknown["status"] == "unknown_repository"

    author = await world.pool.fetchrow("SELECT h.name, h.system FROM events e JOIN humans h ON h.id = e.human_id WHERE e.type = 'commit.linked' LIMIT 1")
    assert (author["name"], author["system"]) == ("GitHub", True)

    coordinator = (await run(world, build, world.coordinator, "s_x")).text
    assert f"looma@{SHA3[:10]} chore: bump deps (Teammate, 2026-12-08)" in coordinator
    assert SHA1[:10] not in coordinator.split("## Коммиты без задачи")[1]
    reviewer = (await run(world, build, await world.reviewer(first), "s_x")).text
    assert f"## Коммиты задачи\n- looma@{SHA1[:10]} feat(orchestrator): rank layout across nodes" in reviewer


async def test_webhook_http(server: RunningServer, world: World) -> None:
    await repos(world)
    ref = await submitted(world)
    body = json.dumps(PUSH).encode()

    def headers(event: str, signed: bytes = body, delivery: str = "d-1", form: bool = False) -> dict[str, str]:
        return {
            "X-GitHub-Event": event,
            "X-GitHub-Delivery": delivery,
            "X-Hub-Signature-256": signature(WEBHOOK_SECRET, signed),
            "Content-Type": "application/x-www-form-urlencoded" if form else "application/json",
        }

    url = f"{server.url}/api/github/webhook"
    async with httpx2.AsyncClient() as http:
        bad = await http.post(url, content=body, headers={**headers("push"), "X-Hub-Signature-256": "sha256=00"})
        assert bad.status_code == 401
        assert (await http.post(url, content=b"{}", headers=headers("ping", b"{}"))).json() == {"status": "pong"}
        assert (await http.post(url, content=b"{}", headers=headers("issues", b"{}"))).status_code == 202

        response = await http.post(url, content=body, headers=headers("push"))
        assert response.status_code == 200, response.text
        assert response.json()["linked"][0] == f"looma@{SHA1[:10]} → {ref}"

        form = urlencode({"payload": json.dumps(PUSH)}).encode()
        response = await http.post(url, content=form, headers=headers("push", form, "d-2", form=True))
        assert response.json() == {"status": "ok", "commits": 0, "linked": []}


# Связь вручную и выкатка


async def test_link_commit(world: World, github: FakeGitHub) -> None:
    await repos(world)
    ref = await submitted(world)
    await run(world, receive_push, payload("LoomaFloat/looma", (sha(1), "fix: no trailer")), None)

    view = await run(world, link_commit, world.coordinator, ref, "looma", sha(1)[:8], github)
    assert (view.sha, view.tasks) == (sha(1), [ref])
    assert github.calls == []
    with pytest.raises(Invalid, match="уже связан"):
        await run(world, link_commit, world.coordinator, ref, "looma", sha(1), github)

    github.push("gihpee/looma-web", sha(2), "feat(web): page\n\nbody")
    view = await run(world, link_commit, world.coordinator, ref, "web", sha(2)[:7], github)
    assert (view.repo, view.subject) == ("web", "feat(web): page")

    with pytest.raises(NotFound, match="Репозитории проекта: looma, web"):
        await run(world, link_commit, world.coordinator, ref, "api", sha(1), github)
    with pytest.raises(Invalid, match="не sha"):
        await run(world, link_commit, world.coordinator, ref, "looma", "HEAD", github)
    with pytest.raises(NotFound, match="LF-99"):
        await run(world, link_commit, world.coordinator, "LF-99", "looma", sha(1), github)
    executor = await world.executor(await run(world, _ready, world))
    with pytest.raises(Forbidden):
        await run(world, link_commit, executor, ref, "looma", sha(1), github)


async def _ready(connection, world: World) -> str:
    view = await save_task(connection, world.coordinator, TaskInput(title="r", goal="g", work="w", checks="c"))
    await move_task(connection, world.coordinator, view.ref, "ready")
    return view.ref


async def test_deploy_moves_task_when_all_repos_included(world: World, github: FakeGitHub) -> None:
    await repos(world)
    ref = await submitted(world)
    other = await submitted(world)
    for n in (1, 2, 3):
        github.push("LoomaFloat/looma", sha(n))
    github.push("gihpee/looma-web", sha(10))
    trailer = f"feat: x\n\nAtlas-Task: {ref}"
    await run(world, receive_push, payload("LoomaFloat/looma", (sha(1), trailer), (sha(3), f"fix\n\nAtlas-Task: {other}")), None)
    await run(world, receive_push, payload("gihpee/looma-web", (sha(10), trailer)), None)

    result = await run(world, record_deploy, world.coordinator, "looma", sha(2)[:8], "staging", github)
    assert result.sha == sha(2)
    assert result.included == [f"looma@{sha(1)[:10]}"]
    assert result.deployed_tasks == []
    assert result.waiting_tasks == {ref: [f"web@{sha(10)[:10]}"], other: [f"looma@{sha(3)[:10]}"]}

    result = await run(world, record_deploy, world.coordinator, "web", sha(10), "staging", github)
    assert result.deployed_tasks == [ref]
    status = await world.pool.fetchval("SELECT status FROM tasks WHERE number = 1")
    assert status == "deployed"

    result = await run(world, record_deploy, world.coordinator, "looma", sha(3), "staging", github)
    assert result.included == [f"looma@{sha(3)[:10]}"], "уже вошедший коммит не проверяется повторно"
    assert result.deployed_tasks == [other]

    with pytest.raises(Invalid, match="окружения"):
        await run(world, record_deploy, world.coordinator, "looma", sha(3), "Prod!", github)


async def test_deploy_skips_tasks_not_submitted(world: World, github: FakeGitHub) -> None:
    await repos(world)
    ref = await submitted(world)
    reviewer = await world.reviewer(ref)
    await run(world, submit_review, reviewer, ref, ReviewInput(round=1, kind="code", verdict="changes", summary="s"))
    github.push("LoomaFloat/looma", sha(1))
    await run(world, receive_push, payload("LoomaFloat/looma", (sha(1), f"x\n\nAtlas-Task: {ref}")), None)

    result = await run(world, record_deploy, world.coordinator, "looma", sha(1), "staging", github)
    assert result.included == [f"looma@{sha(1)[:10]}"]
    assert result.deployed_tasks == []
    assert await world.pool.fetchval("SELECT status FROM tasks WHERE number = 1") == "in_progress"
