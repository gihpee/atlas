"""Этап 2: пакеты контекста, поиск, журнал."""

from __future__ import annotations

import pytest

from atlas.core import transaction
from atlas.core.actor import Actor
from atlas.core.context import build
from atlas.core.decisions import DecisionInput, propose_decision, resolve_decision
from atlas.core.docs import DocInput, SectionInput, save_doc
from atlas.core.errors import Invalid
from atlas.core.journal import journal
from atlas.core.search import search
from atlas.core.tasks import ReadItem, ReportInput, StepInput, TaskInput, move_task, save_task, submit_report

from .core_fixtures import World


async def run(world: World, function, *args, **kwargs):
    async with transaction(world.pool) as connection:
        return await function(connection, *args, **kwargs)


async def pack(world: World, actor: Actor):
    async with transaction(world.pool) as connection:
        return await build(connection, actor, "s_test")


async def set_budget(world: World, budget: int) -> None:
    await world.pool.execute("UPDATE projects SET context_budget = $1", budget)


def paragraph(word: str, size: int) -> str:
    return (f"{word} " * (size // (len(word) + 1))).strip()


async def accepted_decision(world: World, title: str = "Основа") -> str:
    view = await run(world, propose_decision, world.coordinator, DecisionInput(title=title, question="?", choice="да"))
    await run(world, resolve_decision, world.owner, view.ref, "accept")
    return view.ref


async def seed(world: World) -> str:
    """Правило, справка, концепция, урок и задача, которая читает справку и концепцию."""
    basis = await accepted_decision(world)
    await run(
        world,
        save_doc,
        world.coordinator,
        DocInput(slug="rules/code", kind="rule", title="Код", sections=[SectionInput(slug="style", heading="Стиль", body="Коротко.")]),
        basis=basis,
    )
    await run(
        world,
        save_doc,
        world.coordinator,
        DocInput(
            slug="reference/arch",
            kind="reference",
            title="Архитектура",
            sections=[SectionInput(slug="all", heading="Всё", body=paragraph("справка", 6000))],
        ),
    )
    await run(
        world,
        save_doc,
        world.coordinator,
        DocInput(
            slug="concept/catalog",
            kind="concept",
            title="Каталог",
            sections=[SectionInput(slug="weights", heading="Веса", body=paragraph("концепция", 2000))],
        ),
        basis=basis,
    )
    for slug, areas in (("lessons/triton", ["orchestrator"]), ("lessons/css", ["web"])):
        await run(
            world,
            save_doc,
            world.coordinator,
            DocInput(
                slug=slug,
                kind="lesson",
                title=slug,
                areas=areas,
                sections=[SectionInput(slug="text", heading="Урок", body=paragraph("урок", 3000))],
            ),
        )
    view = await run(
        world,
        save_task,
        world.coordinator,
        TaskInput(
            title="Топологии",
            goal="Цель",
            work="Работа",
            checks="Тесты",
            areas=["orchestrator"],
            decisions=[basis],
            read=[ReadItem(ref="reference/arch", note="устройство"), ReadItem(ref="concept/catalog#weights"), ReadItem(ref="rules/code")],
            steps=[StepInput(title="Шаг")],
        ),
    )
    await run(world, move_task, world.coordinator, view.ref, "ready")
    return view.ref


async def test_executor_pack(world: World) -> None:
    ref = await seed(world)
    executor = await world.executor(ref)
    full = await pack(world, executor)

    assert full.cut == []
    text = full.text
    order = [text.index(f"\n## {part}") for part in ("Правила", "Бриф", "Решения задачи", "Что прочитать", "Уроки")]
    assert order == sorted(order)
    assert "Коротко." in text
    assert text.count("#### Стиль") == 1, "правило из «что прочитать» не повторяется"
    assert "> зачем: устройство" in text
    assert "lessons/triton" in text and "lessons/css" not in text
    assert "### LF-D-1 · Основа" in text


@pytest.mark.parametrize(
    ("spare", "expected"),
    [
        (1000, ["reference/arch"]),
        (6800, ["reference/arch", "lessons/triton"]),
        (9500, ["reference/arch", "lessons/triton", "concept/catalog#weights"]),
    ],
)
async def test_budget_cut_order(world: World, spare: int, expected: list[str]) -> None:
    ref = await seed(world)
    executor = await world.executor(ref)
    full = await pack(world, executor)

    await set_budget(world, full.size - spare)
    executor = await world.executor(ref)
    cut = await pack(world, executor)
    assert cut.cut == expected
    assert cut.size <= full.size - spare
    for item in expected:
        assert f"{item} " in cut.text and f"get({item})" in cut.text
    assert "Коротко." in cut.text and "## Бриф" in cut.text


async def test_fixed_part_over_budget(world: World) -> None:
    ref = await seed(world)
    await set_budget(world, 500)
    result = await pack(world, await world.executor(ref))
    assert len(result.cut) == 3
    assert "Несокращаемая часть больше бюджета" in result.text


async def test_coordinator_pack(world: World) -> None:
    ref = await seed(world)
    executor = await world.executor(ref)
    other = await run(
        world, save_task, world.coordinator, TaskInput(title="Сосед", goal="g", work="w", checks="c", areas=["orchestrator", "web"])
    )
    await run(world, move_task, world.coordinator, other.ref, "ready")
    await world.executor(other.ref)
    await run(world, submit_report, executor, ref, ReportInput(done="d", checks="c"))
    waiting = await run(
        world,
        propose_decision,
        world.coordinator,
        DecisionInput(title="Кэш", question="Нужен ли кэш?", default_choice="нет", waits=[other.ref]),
    )

    text = (await pack(world, world.coordinator)).text
    assert f"- {other.ref} · in_progress · Сосед [orchestrator, web] — блок: ждёт решения {waiting.ref} «Кэш»" in text
    assert f"- {waiting.ref} «Кэш» (по умолчанию: нет); ждут: {other.ref}" in text
    assert f"## Ждут ревью\n- {ref} · submitted, круг 1" in text
    assert f"- {ref} и {other.ref}: orchestrator" in text
    assert "## Последние события" in text
    assert "## Решения, принятые с прошлой сессии" not in text
    assert "## Области кода (для areas в брифе)\n- orchestrator: orchestrator/** (looma)\n- web: web/** (looma)" in text

    # Вторая сессия того же человека видит только новое.
    async with transaction(world.pool) as connection:
        from atlas.core.sessions import start_session

        _, second = await start_session(connection, world.owner_human, "coordinator", project="LF")
        await connection.execute("UPDATE sessions SET last_seen_at = now() WHERE id = $1", world.coordinator.session_id)
    await accepted_decision(world, "Новое")
    text = (await pack(world, second)).text
    assert "## События с " in text
    assert "## Решения, принятые с прошлой сессии\n- LF-D-3 «Новое»: да" in text
    assert "task.created" not in text.split("## События с ")[1]


async def test_pack_sizes(world: World, capsys) -> None:
    """Размер пакетов на тестовых данных, похожих на Looma Float."""
    basis = await accepted_decision(world)
    for number in range(3):
        sections = [SectionInput(slug=f"s{i}", heading=f"Правило {i}", body=paragraph("правило", 700)) for i in range(4)]
        doc = DocInput(slug=f"rules/r{number}", kind="rule", title=f"Правила {number}", sections=sections)
        await run(world, save_doc, world.coordinator, doc, basis=basis)
    await run(
        world,
        save_doc,
        world.coordinator,
        DocInput(
            slug="reference/arch",
            kind="reference",
            title="Архитектура",
            sections=[SectionInput(slug=f"p{i}", heading=f"Часть {i}", body=paragraph("справка", 3000)) for i in range(4)],
        ),
    )
    for number in range(6):
        await run(
            world,
            save_doc,
            world.coordinator,
            DocInput(
                slug=f"lessons/l{number}",
                kind="lesson",
                title=f"Урок {number}",
                areas=["orchestrator"],
                sections=[SectionInput(slug="text", heading="Урок", body=paragraph("урок", 900))],
            ),
        )
    refs = []
    for number in range(12):
        view = await run(
            world,
            save_task,
            world.coordinator,
            TaskInput(
                title=f"Задача {number}",
                goal=paragraph("цель", 300),
                work=paragraph("работа", 1200),
                checks=paragraph("проверка", 200),
                areas=["orchestrator"],
                decisions=[basis],
                read=[ReadItem(ref="reference/arch#p1")],
                steps=[StepInput(title=f"Шаг {i}") for i in range(5)],
            ),
        )
        refs.append(view.ref)
        await run(world, move_task, world.coordinator, view.ref, "ready")
    executor = await world.executor(refs[0])
    for ref in refs[1:4]:
        await world.executor(ref)
    await run(world, submit_report, executor, refs[0], ReportInput(done=paragraph("сделано", 800), checks="тесты"))

    sizes = {
        "coordinator": (await pack(world, world.coordinator)).size,
        "executor": (await pack(world, await world.executor(refs[4]))).size,
        "reviewer": (await pack(world, await world.reviewer(refs[0]))).size,
    }
    with capsys.disabled():
        print(f"\nразмер пакетов, символов: {sizes}")
    assert all(size <= 30000 for size in sizes.values())


# Поиск и журнал


async def test_search(world: World) -> None:
    await seed(world)
    hits = await run(world, search, world.project, "топологией")
    assert [(hit.ref, hit.kind, hit.status) for hit in hits] == [("LF-1", "task", "ready")]

    hits = await run(world, search, world.project, "концепции", ["doc"])
    assert [(hit.ref, hit.kind) for hit in hits] == [("concept/catalog#weights", "section")]
    assert "**" in hits[0].snippet

    hits = await run(world, search, world.project, "основа")
    assert ("LF-D-1", "decision") in [(hit.ref, hit.kind) for hit in hits]
    assert await run(world, search, world.project, "урок -урок") == []
    with pytest.raises(Invalid, match="Виды"):
        await run(world, search, world.project, "урок", ["lesson"])


async def test_journal(world: World) -> None:
    ref = await seed(world)
    events = await run(world, journal, world.project, entity=ref)
    assert [event.type for event in events] == ["task.created", "task.status_changed"]
    last = await run(world, journal, world.project, limit=2)
    assert [event.type for event in last] == ["task.created", "task.status_changed"]
    newest = await run(world, journal, world.project, limit=1, newest_first=True)
    assert newest[0].type == "task.status_changed"
    assert newest[0].role == "coordinator"
