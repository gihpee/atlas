"""Ядро 1в: документы, решения, отложенное, разбор находок."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from atlas.core import transaction
from atlas.core.actor import Actor
from atlas.core.decisions import DecisionInput, OptionInput, get_decision, propose_decision, resolve_decision
from atlas.core.deferred import DeferredInput, save_deferred
from atlas.core.docs import DocInput, SectionInput, edit_section, get_doc, save_doc, section_history
from atlas.core.errors import Conflict, Forbidden, Invalid
from atlas.core.findings import triage
from atlas.core.tasks import FindingInput, ReportInput, StepInput, TaskInput, get_task, move_task, save_task, submit_report

from .core_fixtures import World


async def events(world: World, ref: str) -> list[str]:
    rows = await world.pool.fetch("SELECT type FROM events WHERE entity = $1 ORDER BY id", ref)
    return [row["type"] for row in rows]


def doc(slug: str = "concept/catalog", kind: str = "concept", sections=None, **changes) -> DocInput:
    if sections is None:
        sections = [
            SectionInput(slug="weights", heading="Веса", body="Веса лежат в каталоге."),
            SectionInput(slug="nodes", heading="Узлы", body="Узлы тянут веса сами."),
        ]
    return DocInput(slug=slug, kind=kind, title="Каталог", sections=sections, **changes)


def decision(**changes) -> DecisionInput:
    data = {
        "title": "Веса в каталоге",
        "question": "Где хранить веса?",
        "options": [OptionInput(text="в каталоге"), OptionInput(text="на узле", rejected_because="дубли")],
        "choice": "в каталоге",
    }
    data.update(changes)
    return DecisionInput(**data)


async def accepted(world: World, **changes) -> str:
    async with transaction(world.pool) as connection:
        view = await propose_decision(connection, world.coordinator, decision(**changes))
        await resolve_decision(connection, world.coordinator, view.ref, "accept", quote="да, так и делаем")
    return view.ref


async def run(world: World, function, *args, **kwargs):
    async with transaction(world.pool) as connection:
        return await function(connection, *args, **kwargs)


# Документы


async def test_rule_needs_accepted_decision(world: World) -> None:
    rule = doc(slug="rules/code", kind="rule")
    with pytest.raises(Invalid, match="basis"):
        await run(world, save_doc, world.coordinator, rule)
    proposed = (await run(world, propose_decision, world.coordinator, decision())).ref
    with pytest.raises(Invalid, match="proposed"):
        await run(world, save_doc, world.coordinator, rule, basis=proposed)

    basis = await accepted(world)
    view = await run(world, save_doc, world.coordinator, rule, basis=basis)
    assert view.version == 1
    assert [section.basis for section in view.sections] == [basis, basis]
    assert await events(world, "rules/code") == ["doc.created"]


async def test_reference_needs_no_basis(world: World) -> None:
    view = await run(world, save_doc, world.coordinator, doc(slug="reference/ops", kind="reference"))
    assert view.sections[0].basis is None

    task = await run(world, save_task, world.coordinator, TaskInput(title="t", goal="g", work="w", checks="c"))
    await run(world, move_task, world.coordinator, task.ref, "ready")
    executor = await world.executor(task.ref)
    with pytest.raises(Forbidden):
        await run(world, save_doc, executor, doc(slug="reference/other", kind="reference"))


async def test_structure_changes(world: World) -> None:
    basis = await accepted(world)
    await run(world, save_doc, world.coordinator, doc(), basis=basis)

    changed = doc(
        sections=[
            SectionInput(slug="nodes", heading="Узлы и кэш"),
            SectionInput(slug="limits", heading="Пределы", body="Не больше 4 узлов."),
        ]
    )
    view = await run(world, save_doc, world.coordinator, changed, base_version=1, basis=basis)
    assert view.version == 2
    assert [(s.ref, s.heading, s.version) for s in view.sections] == [
        ("concept/catalog#nodes", "Узлы и кэш", 2),
        ("concept/catalog#limits", "Пределы", 1),
    ]
    assert view.sections[0].body == "Узлы тянут веса сами."

    restored = doc(sections=[SectionInput(slug="weights", heading="Веса", body="Веса снова здесь."), *changed.sections])
    view = await run(world, save_doc, world.coordinator, restored, base_version=2, basis=basis)
    assert view.sections[0].body == "Веса снова здесь."
    assert view.sections[0].version == 2

    same = await run(world, save_doc, world.coordinator, restored, base_version=3, basis=basis)
    assert [s.version for s in same.sections] == [2, 2, 1]
    with pytest.raises(Invalid, match="edit_section"):
        await run(world, save_doc, world.coordinator, doc(), base_version=4, basis=basis)
    with pytest.raises(Invalid, match="вид документа"):
        await run(world, save_doc, world.coordinator, doc(kind="reference"), base_version=3)
    with pytest.raises(Conflict):
        await run(world, save_doc, world.coordinator, restored, base_version=1, basis=basis)
    with pytest.raises(Invalid, match="дважды"):
        await run(world, save_doc, world.coordinator, doc(sections=[*changed.sections, *changed.sections]), base_version=4, basis=basis)
    assert await events(world, "concept/catalog") == ["doc.created"] + ["doc.structure_changed"] * 3


async def test_edit_section_and_history(world: World) -> None:
    basis = await accepted(world)
    await run(world, save_doc, world.coordinator, doc(), basis=basis)
    section = await run(
        world, edit_section, world.coordinator, "concept/catalog#weights", "Веса в S3.", base_version=1, basis=basis
    )
    assert (section.body, section.version, section.basis) == ("Веса в S3.", 2, basis)
    with pytest.raises(Conflict) as conflict:
        await run(world, edit_section, world.coordinator, "concept/catalog#weights", "x", base_version=1, basis=basis)
    assert conflict.value.current_version == 2
    with pytest.raises(Invalid, match="base_version"):
        await run(world, edit_section, world.coordinator, "concept/catalog#weights", "x", base_version=None, basis=basis)

    history = await run(world, section_history, world.project, "concept/catalog#weights")
    assert [(v.version, v.body, v.human) for v in history] == [
        (1, "Веса лежат в каталоге.", "owner"),
        (2, "Веса в S3.", "owner"),
    ]


async def test_executor_grant(world: World) -> None:
    basis = await accepted(world)
    await run(world, save_doc, world.coordinator, doc(), basis=basis)
    await run(world, save_doc, world.coordinator, doc(slug="rules/code", kind="rule"), basis=basis)
    with pytest.raises(Invalid, match="concept"):
        await run(
            world,
            save_task,
            world.coordinator,
            TaskInput(title="t", goal="g", work="w", checks="c", grants=["rules/code"]),
        )
    task = await run(
        world,
        save_task,
        world.coordinator,
        TaskInput(title="t", goal="g", work="w", checks="c", grants=["concept/catalog#weights"]),
    )
    await run(world, move_task, world.coordinator, task.ref, "ready")
    executor = await world.executor(task.ref)

    section = await run(world, edit_section, executor, "concept/catalog#weights", "По брифу.", base_version=1)
    assert section.basis == task.ref
    with pytest.raises(Forbidden):
        await run(world, edit_section, executor, "concept/catalog#nodes", "Без права.", base_version=1)
    with pytest.raises(Forbidden):
        await run(world, edit_section, executor, "rules/code#weights", "Правило.", base_version=1)

    await run(world, submit_report, executor, task.ref, ReportInput(done="d", checks="c"))
    with pytest.raises(Invalid, match="in_progress"):
        await run(world, edit_section, executor, "concept/catalog#weights", "Поздно.", base_version=2)


# Решения


async def test_decision_resolution(world: World) -> None:
    view = await run(world, propose_decision, world.coordinator, decision())
    assert (view.ref, view.status, view.proposed_by) == ("LF-D-1", "proposed", "owner")

    with pytest.raises(Invalid, match="quote"):
        await run(world, resolve_decision, world.coordinator, view.ref, "accept")
    resolved = await run(world, resolve_decision, world.coordinator, view.ref, "accept", quote="  да  ")
    assert (resolved.status, resolved.quote, resolved.choice, resolved.version) == ("accepted", "да", "в каталоге", 2)
    assert resolved.resolved_by == "owner"
    with pytest.raises(Invalid, match="accepted"):
        await run(world, resolve_decision, world.coordinator, view.ref, "reject", quote="нет")

    open_question = await run(world, propose_decision, world.coordinator, decision(choice=None))
    with pytest.raises(Invalid, match="choice"):
        await run(world, resolve_decision, world.owner, open_question.ref, "accept")
    resolved = await run(world, resolve_decision, world.owner, open_question.ref, "accept", choice="на узле")
    assert (resolved.choice, resolved.quote) == ("на узле", None)

    by_default = await run(world, propose_decision, world.coordinator, decision(choice=None, default_choice="ждать"))
    resolved = await run(world, resolve_decision, world.owner, by_default.ref, "accept")
    assert resolved.choice == "ждать"

    rejected = await run(world, propose_decision, world.coordinator, decision())
    resolved = await run(world, resolve_decision, world.owner, rejected.ref, "reject")
    assert resolved.status == "rejected"
    assert await events(world, view.ref) == ["decision.proposed", "decision.resolved"]


async def test_decision_resolution_rights(world: World) -> None:
    task = await run(world, save_task, world.coordinator, TaskInput(title="t", goal="g", work="w", checks="c"))
    await run(world, move_task, world.coordinator, task.ref, "ready")
    executor = await world.executor(task.ref)
    with pytest.raises(Forbidden, match="question"):
        await run(world, propose_decision, executor, decision())
    view = await run(world, propose_decision, world.coordinator, decision())
    with pytest.raises(Forbidden):
        await run(world, resolve_decision, executor, view.ref, "accept", quote="да")


async def test_supersede(world: World) -> None:
    proposed = await run(world, propose_decision, world.coordinator, decision())
    with pytest.raises(Invalid, match="только принятое"):
        await run(world, propose_decision, world.coordinator, decision(supersedes=proposed.ref))

    old = await accepted(world)
    new = await run(world, propose_decision, world.coordinator, decision(choice="на узле", supersedes=old))
    assert (await run(world, get_decision, world.project, old)).status == "accepted"
    await run(world, resolve_decision, world.owner, new.ref, "accept")

    old_view = await run(world, get_decision, world.project, old)
    assert (old_view.status, old_view.superseded_by) == ("superseded", new.ref)
    assert (await run(world, get_decision, world.project, new.ref)).supersedes == old


async def test_waiting_task_is_blocked(world: World) -> None:
    await run(world, save_doc, world.coordinator, doc(slug="reference/ops", kind="reference"))
    task = await run(
        world,
        save_task,
        world.coordinator,
        TaskInput(title="t", goal="g", work="w", checks="c", steps=[StepInput(title="s")]),
    )
    view = await run(
        world, propose_decision, world.coordinator, decision(waits=[task.ref], affects=["reference/ops#weights"])
    )
    assert view.waiting_tasks == [task.ref]
    assert view.affects == ["reference/ops#weights"]
    assert (await run(world, get_task, world.project, task.ref)).blocked != []

    await run(world, resolve_decision, world.owner, view.ref, "accept")
    assert (await run(world, get_task, world.project, task.ref)).blocked == []


# Отложенное


async def test_deferred(world: World) -> None:
    with pytest.raises(ValidationError):
        DeferredInput(kind="deferred", title="t", return_when="  ")
    item = DeferredInput(kind="debt", title="Ручной деплой", why_not_now="нет CI", return_when="появится CI")
    view = await run(world, save_deferred, world.coordinator, item)
    assert (view.ref, view.status, view.version) == ("LF-B-1", "open", 1)

    with pytest.raises(Invalid, match="resolution"):
        await run(world, save_deferred, world.coordinator, item.model_copy(update={"status": "returned"}), view.ref, 1)
    with pytest.raises(Invalid, match="причина"):
        await run(world, save_deferred, world.coordinator, item.model_copy(update={"status": "closed"}), view.ref, 1)

    task = await run(world, save_task, world.coordinator, TaskInput(title="CI", goal="g", work="w", checks="c"))
    returned = item.model_copy(update={"status": "returned", "resolution": task.ref})
    view = await run(world, save_deferred, world.coordinator, returned, view.ref, 1)
    assert (view.status, view.resolution, view.version) == ("returned", task.ref, 2)
    with pytest.raises(Conflict):
        await run(world, save_deferred, world.coordinator, returned, view.ref, 1)
    assert await events(world, view.ref) == ["deferred.created", "deferred.edited"]


# Разбор находок


async def findings(world: World) -> tuple[str, Actor]:
    task = await run(world, save_task, world.coordinator, TaskInput(title="t", goal="g", work="w", checks="c"))
    await run(world, move_task, world.coordinator, task.ref, "ready")
    executor = await world.executor(task.ref)
    report = ReportInput(
        done="d",
        checks="c",
        findings=[
            FindingInput(kind="question", text="Где хранить веса?"),
            FindingInput(kind="idea", text="Кэш на узле"),
            FindingInput(kind="lesson", text="Triton долго компилирует"),
            FindingInput(kind="error", severity="minor", text="Опечатка в логе"),
            FindingInput(kind="discrepancy", severity="major", text="Бриф расходится с кодом"),
        ],
    )
    await run(world, submit_report, executor, task.ref, report)
    return task.ref, executor


async def test_triage(world: World) -> None:
    task_ref, executor = await findings(world)
    with pytest.raises(Forbidden):
        await run(world, triage, executor, "LF-F-1", "dismiss", reason="нет")

    found = await run(world, triage, world.coordinator, "LF-F-1", "decision", payload=decision().model_dump())
    assert (found.status, found.resolution) == ("converted", "LF-D-1")
    found = await run(
        world,
        triage,
        world.coordinator,
        "LF-F-2",
        "deferred",
        payload={"kind": "deferred", "title": "Кэш", "return_when": "узлов больше 4"},
    )
    assert found.resolution == "LF-B-1"
    found = await run(
        world,
        triage,
        world.coordinator,
        "LF-F-3",
        "lesson",
        payload={"slug": "lessons/triton", "title": "Triton", "areas": ["orchestrator"], "body": "Греть заранее."},
    )
    assert found.resolution == "lessons/triton"
    lesson = await run(world, get_doc, world.project, "lessons/triton")
    assert (lesson.kind, lesson.sections[0].body) == ("lesson", "Греть заранее.")
    found = await run(
        world,
        triage,
        world.coordinator,
        "LF-F-4",
        "task",
        payload={"title": "Опечатка", "goal": "g", "work": "w", "checks": "c"},
    )
    assert found.resolution == "LF-2"

    with pytest.raises(Invalid, match="reason"):
        await run(world, triage, world.coordinator, "LF-F-5", "dismiss")
    with pytest.raises(Invalid, match="payload"):
        await run(world, triage, world.coordinator, "LF-F-5", "deferred", payload={"title": "x"})
    found = await run(world, triage, world.coordinator, "LF-F-5", "dismiss", reason="бриф поправлен")
    assert (found.status, found.resolution) == ("dismissed", "бриф поправлен")
    with pytest.raises(Invalid, match="открытая"):
        await run(world, triage, world.coordinator, "LF-F-5", "dismiss", reason="ещё раз")

    task = await run(world, get_task, world.project, task_ref)
    assert {f.status for f in task.findings} == {"converted", "dismissed"}
    assert await events(world, "LF-F-1") == ["finding.triaged"]
