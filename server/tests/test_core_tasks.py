"""Ядро 1б: задачи, шаги, переходы, отчёты, ревью, находки."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from atlas.core import transaction
from atlas.core.actor import Actor
from atlas.core.errors import Conflict, Forbidden, Invalid, NotFound
from atlas.core.tasks import (
    _MOVES,
    FindingInput,
    ReadItem,
    ReportInput,
    ReviewInput,
    StepInput,
    TaskInput,
    TaskView,
    get_task,
    list_tasks,
    move_task,
    save_task,
    submit_report,
    submit_review,
    update_step,
)

from .core_fixtures import World


def brief(**changes) -> TaskInput:
    data = {
        "title": "Топологии движков",
        "goal": "Реплика на нескольких узлах",
        "work": "Сделать раскладку рангов",
        "checks": "Тесты оркестратора",
        "steps": [StepInput(title="Договор"), StepInput(title="Раскладка")],
        "areas": ["orchestrator"],
    }
    data.update(changes)
    return TaskInput(**data)


async def create(world: World, **changes) -> TaskView:
    async with transaction(world.pool) as connection:
        return await save_task(connection, world.coordinator, brief(**changes))


async def ready(world: World, **changes) -> TaskView:
    view = await create(world, **changes)
    async with transaction(world.pool) as connection:
        return await move_task(connection, world.coordinator, view.ref, "ready")


async def add_decision(world: World, status: str = "proposed") -> str:
    number = await world.pool.fetchval(
        "INSERT INTO counters (project_id, kind, value) VALUES ($1, 'decision', 1)"
        " ON CONFLICT (project_id, kind) DO UPDATE SET value = counters.value + 1 RETURNING value",
        world.project.id,
    )
    await world.pool.execute(
        "INSERT INTO decisions (project_id, number, title, question, status, choice, proposed_by_human)"
        " VALUES ($1, $2, 'Топология в договоре', 'Где топология?', $3, $4, $5)",
        world.project.id,
        number,
        status,
        "в договоре" if status == "accepted" else None,
        world.owner_human.id,
    )
    return f"LF-D-{number}"


async def events(world: World, ref: str) -> list[str]:
    rows = await world.pool.fetch("SELECT type FROM events WHERE entity = $1 ORDER BY id", ref)
    return [row["type"] for row in rows]


async def test_create_task(world: World) -> None:
    decision = await add_decision(world, "accepted")
    view = await create(world, decisions=[decision], read=[ReadItem(ref=decision, note="основа")])

    assert view.ref == "LF-1"
    assert view.status == "draft"
    assert view.round == 1
    assert view.version == 1
    assert [step.number for step in view.steps] == [1, 2]
    assert view.decisions[0].status == "accepted"
    assert view.read == [ReadItem(ref=decision, note="основа")]
    assert view.blocked == []
    assert await events(world, "LF-1") == ["task.created"]


async def test_create_validates_references(world: World) -> None:
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="Неизвестные области"):
            await save_task(connection, world.coordinator, brief(areas=["kernel"]))
    async with transaction(world.pool) as connection:
        with pytest.raises(NotFound, match="^Поле decisions: .*LF-D-9"):
            await save_task(connection, world.coordinator, brief(decisions=["LF-D-9"]))
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="^Поле read: .*«docs/DESIGN.md».*Путь к файлу репозитория"):
            await save_task(connection, world.coordinator, brief(read=[ReadItem(ref="docs/DESIGN.md")]))
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="не из проекта"):
            await save_task(connection, world.coordinator, brief(read=[ReadItem(ref="XX-1")]))
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="decision"):
            await save_task(connection, world.coordinator, brief(decisions=["LF-1"]))


async def test_edit_brief_with_version(world: World) -> None:
    view = await create(world)
    async with transaction(world.pool) as connection:
        edited = await save_task(connection, world.coordinator, brief(goal="Новая цель"), ref=view.ref, base_version=1)
    assert edited.version == 2
    assert edited.goal == "Новая цель"
    async with transaction(world.pool) as connection:
        with pytest.raises(Conflict) as conflict:
            await save_task(connection, world.coordinator, brief(goal="Другая"), ref=view.ref, base_version=1)
    assert conflict.value.current_version == 2
    assert await events(world, view.ref) == ["task.created", "task.brief_edited"]


async def test_self_dependency_is_rejected(world: World) -> None:
    view = await create(world)
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="от самой себя"):
            await save_task(connection, world.coordinator, brief(depends_on=[view.ref]), ref=view.ref, base_version=1)


async def test_steps_edit(world: World) -> None:
    view = await create(world)
    steps = [StepInput(number=2, title="Раскладка рангов"), StepInput(title="Приёмка"), StepInput(number=1, title="Договор")]
    async with transaction(world.pool) as connection:
        edited = await save_task(connection, world.coordinator, brief(steps=steps), ref=view.ref, base_version=1)
    assert [(step.number, step.title) for step in edited.steps] == [(2, "Раскладка рангов"), (3, "Приёмка"), (1, "Договор")]

    async with transaction(world.pool) as connection:
        edited = await save_task(
            connection, world.coordinator, brief(steps=[StepInput(number=3, title="Приёмка")]), ref=view.ref, base_version=2
        )
    assert [step.number for step in edited.steps] == [3]

    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="нет шага 1"):
            await save_task(connection, world.coordinator, brief(steps=[StepInput(number=1, title="x")]), ref=view.ref, base_version=3)


async def test_started_step_cannot_be_removed(world: World) -> None:
    view = await ready(world)
    executor = await world.executor(view.ref)
    async with transaction(world.pool) as connection:
        await update_step(connection, executor, view.ref, 1, status="done")
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="только шаг pending"):
            await save_task(connection, world.coordinator, brief(steps=[StepInput(number=2, title="x")]), ref=view.ref, base_version=1)


@pytest.mark.parametrize("source", ["draft", "ready", "cancelled"])
@pytest.mark.parametrize("target", ["draft", "ready", "in_progress", "submitted", "deployed", "accepted", "cancelled"])
async def test_move_task_matrix(world: World, source: str, target: str) -> None:
    view = await create(world)
    await world.pool.execute("UPDATE tasks SET status = $1", source)
    async with transaction(world.pool) as connection:
        if target in _MOVES[source]:
            moved = await move_task(connection, world.coordinator, view.ref, target)
            assert moved.status == target
        else:
            with pytest.raises(Invalid, match="move_task не переводит"):
                await move_task(connection, world.coordinator, view.ref, target)


async def test_executor_needs_ready_task(world: World) -> None:
    view = await create(world)
    with pytest.raises(Invalid, match="ready или in_progress"):
        await world.executor(view.ref)
    with pytest.raises(Invalid, match="submitted или deployed"):
        await world.reviewer(view.ref)


async def test_executor_start_moves_task_to_work(world: World) -> None:
    view = await ready(world)
    await world.executor(view.ref)
    await world.executor(view.ref)
    async with transaction(world.pool) as connection:
        current = await get_task(connection, world.project, view.ref)
    assert current.status == "in_progress"
    assert (await events(world, view.ref)).count("task.status_changed") == 2


async def test_executor_rights(world: World) -> None:
    first = await ready(world)
    second = await ready(world)
    executor = await world.executor(first.ref)
    async with transaction(world.pool) as connection:
        with pytest.raises(Forbidden):
            await save_task(connection, executor, brief())
    async with transaction(world.pool) as connection:
        with pytest.raises(Forbidden, match="только в своей задаче"):
            await update_step(connection, executor, second.ref, 1, status="done")
    async with transaction(world.pool) as connection:
        with pytest.raises(Forbidden):
            await move_task(connection, executor, first.ref, "cancelled")
    async with transaction(world.pool) as connection:
        with pytest.raises(Forbidden):
            await submit_review(connection, executor, first.ref, _review(1, "accept"))


async def test_update_step(world: World) -> None:
    view = await ready(world)
    executor = await world.executor(view.ref)
    async with transaction(world.pool) as connection:
        step = await update_step(connection, executor, view.ref, 1, status="in_progress", note="начал")
    assert (step.status, step.note, step.version) == ("in_progress", "начал", 2)
    async with transaction(world.pool) as connection:
        with pytest.raises(Conflict):
            await update_step(connection, executor, view.ref, 1, status="done", base_version=1)
    async with transaction(world.pool) as connection:
        with pytest.raises(NotFound):
            await update_step(connection, executor, view.ref, 9, status="done")


def _review(round: int, verdict: str, **changes) -> ReviewInput:
    return ReviewInput(round=round, kind="code", verdict=verdict, summary="итог", **changes)


async def test_full_cycle_with_rounds(world: World) -> None:
    view = await ready(world)
    executor = await world.executor(view.ref)
    async with transaction(world.pool) as connection:
        submitted = await submit_report(
            connection,
            executor,
            view.ref,
            ReportInput(
                done="раскладка",
                checks="тесты прошли",
                findings=[FindingInput(kind="question", text="Нужна ли топология в админке?")],
            ),
        )
    assert submitted.status == "submitted"
    assert submitted.findings[0].ref == "LF-F-1"

    reviewer = await world.reviewer(view.ref)
    async with transaction(world.pool) as connection:
        returned = await submit_review(
            connection,
            reviewer,
            view.ref,
            _review(1, "changes", findings=[FindingInput(kind="error", severity="major", text="Ранг не поднимается")]),
        )
    assert (returned.status, returned.round) == ("in_progress", 2)
    error = next(finding for finding in returned.findings if finding.kind == "error")
    assert (error.round, error.status) == (1, "open")

    executor = await world.executor(view.ref)
    async with transaction(world.pool) as connection:
        await submit_report(connection, executor, view.ref, ReportInput(done="исправлено", checks="тесты прошли"))
    reviewer = await world.reviewer(view.ref)
    async with transaction(world.pool) as connection:
        accepted = await submit_review(connection, reviewer, view.ref, _review(2, "accept", fixed=[error.ref]))
    assert accepted.status == "accepted"
    assert next(f for f in accepted.findings if f.ref == error.ref).status == "fixed"
    assert [(r.round, r.verdict) for r in accepted.reviews] == [(1, "changes"), (2, "accept")]
    assert await events(world, view.ref) == [
        "task.created",
        "task.status_changed",
        "task.status_changed",
        "session.started",
        "report.submitted",
        "task.status_changed",
        "session.started",
        "review.submitted",
        "task.status_changed",
        "task.round_started",
        "session.started",
        "report.submitted",
        "task.status_changed",
        "session.started",
        "review.submitted",
        "task.status_changed",
    ]


async def test_review_checks(world: World) -> None:
    view = await ready(world)
    executor = await world.executor(view.ref)
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="submitted или deployed"):
            await submit_review(connection, world.coordinator, view.ref, _review(1, "accept"))
    async with transaction(world.pool) as connection:
        await submit_report(connection, executor, view.ref, ReportInput(done="d", checks="c"))
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="на круге 1"):
            await submit_review(connection, world.coordinator, view.ref, _review(2, "accept"))
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="не открытая находка"):
            await submit_review(connection, world.coordinator, view.ref, _review(1, "accept", fixed=["LF-F-5"]))
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="in_progress"):
            await submit_report(connection, executor, view.ref, ReportInput(done="d", checks="c"))


async def test_blocked_reasons(world: World) -> None:
    decision = await add_decision(world)
    dependency = await create(world, title="Раньше")
    view = await create(
        world,
        decisions=[decision],
        depends_on=[dependency.ref],
        steps=[StepInput(title="Первый", decisions=[decision])],
    )
    assert view.blocked == [
        f"ждёт решения {decision} «Топология в договоре»",
        f"шаг 1 ждёт решения {decision} «Топология в договоре»",
        "ждёт задачу LF-1 (draft)",
    ]
    async with transaction(world.pool) as connection:
        cards = await list_tasks(connection, world.project)
    assert [card.ref for card in cards] == ["LF-1", "LF-2"]
    assert cards[1].blocked == view.blocked


def test_finding_severity_rules() -> None:
    with pytest.raises(ValidationError, match="нужна severity"):
        FindingInput(kind="error", text="x")
    with pytest.raises(ValidationError, match="не указывается"):
        FindingInput(kind="idea", severity="minor", text="x")


async def test_closed_task_brief_is_frozen(world: World) -> None:
    view = await create(world)
    async with transaction(world.pool) as connection:
        await move_task(connection, world.coordinator, view.ref, "cancelled")
    async with transaction(world.pool) as connection:
        with pytest.raises(Invalid, match="закрытой задачи"):
            await save_task(connection, world.coordinator, brief(), ref=view.ref, base_version=1)


async def test_owner_acts_without_session(world: World) -> None:
    owner: Actor = world.owner
    async with transaction(world.pool) as connection:
        view = await save_task(connection, owner, brief())
    row = await world.pool.fetchrow("SELECT session_id, human_id FROM events WHERE entity = $1", view.ref)
    assert row["session_id"] is None
    assert row["human_id"] == world.owner_human.id
