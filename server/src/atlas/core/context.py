"""Пакет контекста, который возвращает `start_session` (DESIGN.md, раздел 7).

Бюджет проекта считается в символах пакета.
Если пакет больше бюджета, сокращаются по порядку: справка, уроки, разделы из «что прочитать»;
сокращённая часть заменяется строкой со ссылкой для `get`.
Правила, бриф, решения и открытые находки не сокращаются.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from atlas.core import render
from atlas.core.actor import Actor, Project, Role
from atlas.core.decisions import get_decision, list_decisions
from atlas.core.deferred import get_deferred
from atlas.core.docs import get_doc, get_section, list_docs
from atlas.core.findings import get_finding
from atlas.core.git import commit_line, task_commits, unlinked_commits
from atlas.core.journal import count_events, describe, journal
from atlas.core.projects import area_lines
from atlas.core.refs import Kind, parse, task
from atlas.core.sessions import previous_coordinator_seen
from atlas.core.store import Connection
from atlas.core.tasks import CLOSED, TaskCard, TaskView, finding_view, get_task, list_tasks

# Порядок сокращения.
KEEP, REFERENCE, LESSON, READ = 0, 1, 2, 3

# Сколько событий показывать координатору.
EVENTS_LIMIT = 80
FIRST_SESSION_EVENTS = 30
COMMITS_LIMIT = 30

_FOOTER_RESERVE = 400


@dataclass
class Block:
    text: str
    rank: int = KEEP
    ref: str | None = None
    stub: str | None = None
    cut: bool = False

    @property
    def shown(self) -> str:
        return self.stub if self.cut and self.stub else self.text


class Pack(BaseModel):
    text: str
    size: int
    budget: int
    cut: list[str]


def assemble(head: str, parts: list[tuple[str, list[Block]]], budget: int) -> Pack:
    parts = [(heading, blocks) for heading, blocks in parts if blocks]

    def body() -> str:
        rendered = [head]
        for heading, blocks in parts:
            shown = [block.shown.rstrip() for block in blocks]
            separator = "\n\n" if any("\n" in text for text in shown) else "\n"
            rendered.append(f"## {heading}\n" + separator.join(shown) + "\n")
        return "\n".join(rendered)

    text = body()
    candidates = sorted(
        (block for _, blocks in parts for block in blocks if block.rank != KEEP and block.stub),
        key=lambda block: (block.rank, -len(block.text)),
    )
    cut: list[str] = []
    size = len(text)
    for block in candidates:
        if size + _FOOTER_RESERVE <= budget:
            break
        size -= len(block.text) - len(block.stub)
        block.cut = True
        cut.append(block.ref or "?")
    text = body()
    footer = f"Пакет ≈ {len(text)} символов при бюджете {budget}."
    if cut:
        footer += f" Сокращено до ссылок: {', '.join(cut)} — читать через get."
    if len(text) > budget:
        footer += " Несокращаемая часть больше бюджета."
    text = f"{text}\n---\n{footer}\n"
    return Pack(text=text, size=len(text), budget=budget, cut=cut)


def _header(actor: Actor, key: str) -> str:
    project = actor.project
    target = f" · {task(project.key, actor.task_number)}" if actor.task_number else ""
    again = "той же ролью" + (" и задачей" if actor.task_number else " и проектом")
    hints = {
        Role.COORDINATOR: (
            "Решение владельца фиксируется resolve_decision с его дословной цитатой. "
            "Бриф — save_task, доска — move_task, находки — triage."
        ),
        Role.EXECUTOR: (
            "Ход работы — update_step, итог круга — submit_report. "
            "Вопрос владельцу, расхождение, урок — находка в отчёте."
        ),
        Role.REVIEWER: "Итог — submit_review: accept или changes с fix_plan; находки — в ревью.",
    }
    return (
        f"# Atlas · {project.key} «{project.name}» · {actor.role.value}{target}\n"
        f"Ключ сессии: {key}\n"
        f"Передавать параметром session в каждой операции Atlas. Потерян — start_session заново с {again}.\n"
        f"{hints[actor.role]}\n"
    )


async def _rules(connection: Connection, project: Project) -> list[Block]:
    return [Block(render.doc(view, level=3), ref=view.ref) for view in await list_docs(connection, project, ["rule"])]


async def build(connection: Connection, actor: Actor, key: str) -> Pack:
    head = _header(actor, key)
    if actor.role == Role.COORDINATOR:
        parts = await _coordinator(connection, actor)
    else:
        parts = await _worker(connection, actor)
    return assemble(head, parts, actor.project.context_budget)


# Координатор


async def _coordinator(connection: Connection, actor: Actor) -> list[tuple[str, list[Block]]]:
    project = actor.project
    since = await previous_coordinator_seen(connection, actor)
    cards = await list_tasks(connection, project, ["draft", "ready", "in_progress", "submitted", "deployed"])
    closed = await connection.fetch(
        "SELECT status, count(*) FROM tasks WHERE project_id = $1 AND status = ANY($2) GROUP BY status",
        project.id,
        list(CLOSED),
    )
    board = [Block(render.card_line(card)) for card in cards]
    if closed:
        board.append(Block("Закрыто: " + ", ".join(f"{row['status']} {row['count']}" for row in closed) + "."))

    proposed = [Block(render.decision_line(view)) for view in await list_decisions(connection, project, ["proposed"])]
    accepted = []
    if since is not None:
        accepted = [
            Block(render.decision_line(view))
            for view in await list_decisions(connection, project, ["accepted"], resolved_since=since)
        ]

    review_queue = [Block(f"- {card.ref} · {card.status}, круг {card.round} · {card.title}") for card in cards if card.status in ("submitted", "deployed")]
    findings = [Block(line) for line in await _open_findings(connection, project)]

    limit = EVENTS_LIMIT if since else FIRST_SESSION_EVENTS
    events = await journal(connection, project, since=since, exclude_session=actor.session_id, limit=limit)
    total = await count_events(connection, project, since, actor.session_id)
    event_blocks = [Block("- " + describe(event)) for event in events]
    if total > len(events):
        event_blocks.insert(0, Block(f"Показаны последние {len(events)} из {total}."))
    events_heading = f"События с {since:%Y-%m-%d %H:%M}" if since else "Последние события"

    unlinked = [
        Block(commit_line(commit)) for commit in await unlinked_commits(connection, project, since, limit=COMMITS_LIMIT)
    ]

    return [
        ("Правила", await _rules(connection, project)),
        ("Доска", board),
        ("Решения ждут владельца", proposed),
        ("Решения, принятые с прошлой сессии", accepted),
        ("Ждут ревью", review_queue),
        ("Открытые находки", findings),
        (events_heading, event_blocks),
        ("Задачи в работе на одних областях", [Block(line) for line in _overlaps(cards)]),
        ("Коммиты без задачи (связать: link_commit)", unlinked),
        ("Области кода (для areas в брифе)", [Block(line) for line in await area_lines(connection, project)]),
    ]


async def _open_findings(connection: Connection, project: Project, task_number: int | None = None) -> list[str]:
    rows = await connection.fetch(
        "SELECT f.*, t.number AS task_number FROM findings f JOIN tasks t ON t.id = f.task_id"
        " WHERE f.project_id = $1 AND f.status = 'open' AND ($2::int IS NULL OR t.number = $2) ORDER BY f.number",
        project.id,
        task_number,
    )
    return [
        render.finding_line(finding_view(project, row), None if task_number else task(project.key, row["task_number"]))
        for row in rows
    ]


def _overlaps(cards: list[TaskCard], only: TaskCard | None = None) -> list[str]:
    active = [card for card in cards if card.status in ("in_progress", "submitted", "deployed")]
    lines = []
    for index, first in enumerate(active):
        for second in active[index + 1 :]:
            if only is not None and only.ref not in (first.ref, second.ref):
                continue
            if shared := sorted(set(first.areas) & set(second.areas)):
                lines.append(f"- {first.ref} и {second.ref}: {', '.join(shared)}")
    return lines


# Исполнитель и проверяющий


async def _worker(connection: Connection, actor: Actor) -> list[tuple[str, list[Block]]]:
    project = actor.project
    ref = task(project.key, actor.task_number)
    view = await get_task(connection, project, ref)

    decision_refs = [d.ref for d in view.decisions]
    for step in view.steps:
        decision_refs += [d for d in step.decisions if d not in decision_refs]
    decisions = [Block(render.decision(await get_decision(connection, project, d), level=3), ref=d) for d in decision_refs]

    findings = [Block(line) for line in await _open_findings(connection, project, actor.task_number)]
    past = render.task_rounds(view, rounds=set(range(1, view.round)))
    current = render.task_rounds(view, rounds={view.round}) if actor.role == Role.REVIEWER else ""
    commits = []
    if actor.role == Role.REVIEWER:
        commits = [Block(commit_line(commit)) for commit in await task_commits(connection, project, ref)]

    rules = await _rules(connection, project)
    rule_refs = {block.ref for block in rules}
    reads = [
        block
        for item in view.read
        if (block := await _read_block(connection, project, item.ref, item.note, rule_refs, set(decision_refs)))
    ]
    read_docs = {parse(item.ref).doc for item in view.read if parse(item.ref).kind in (Kind.DOC, Kind.SECTION)}
    lessons = [
        Block(render.doc(lesson, level=3), rank=LESSON, ref=lesson.ref, stub=render.stub(lesson.ref, lesson.title))
        for lesson in await _lessons(connection, project, view.areas)
        if lesson.ref not in read_docs
    ]
    cards = await list_tasks(connection, project, ["in_progress", "submitted", "deployed"])
    me = next((card for card in cards if card.ref == ref), None)
    neighbours = _overlaps(cards, only=me) if me else []

    return [
        ("Правила", rules),
        ("Бриф", [Block(render.task_brief(view, level=3))]),
        ("Решения задачи", decisions),
        ("Открытые находки", findings),
        ("Прошлые круги", [Block(past)] if past else []),
        ("Текущий круг", [Block(current)] if current else []),
        ("Коммиты задачи", commits),
        ("Что прочитать", reads),
        ("Уроки по областям задачи", lessons),
        ("Другие задачи в работе на тех же областях", [Block(line) for line in neighbours]),
    ]


async def _read_block(
    connection: Connection, project: Project, text: str, note: str | None, rule_refs: set[str], decision_refs: set[str]
) -> Block | None:
    ref = parse(text)
    why = f"\n> зачем: {note}" if note else ""
    if ref.kind == Kind.SECTION:
        document = await get_doc(connection, project, ref.doc)
        if document.ref in rule_refs:
            return None
        section = await get_section(connection, project, text)
        rank = REFERENCE if document.kind == "reference" else READ
        title = f"{document.title} / {section.heading}"
        return Block(
            render.section(section, level=3, title=document.title) + why, rank, text, render.stub(text, title) + why
        )
    if ref.kind == Kind.DOC:
        document = await get_doc(connection, project, ref.doc)
        if document.ref in rule_refs:
            return None
        rank = REFERENCE if document.kind == "reference" else READ
        return Block(render.doc(document, level=3) + why, rank, text, render.stub(text, document.title) + why)
    if ref.kind == Kind.DECISION:
        if text in decision_refs:
            return None
        view = await get_decision(connection, project, text)
        return Block(render.decision(view, level=3) + why, READ, text, render.stub(text, view.title) + why)
    if ref.kind == Kind.TASK:
        view: TaskView = await get_task(connection, project, text)
        return Block(render.task_brief(view, level=3) + why, READ, text, render.stub(text, view.title) + why)
    if ref.kind == Kind.DEFERRED:
        view = await get_deferred(connection, project, text)
        return Block(render.deferred(view, level=3) + why, READ, text, render.stub(text, view.title) + why)
    finding = await get_finding(connection, project, text)
    return Block(render.finding_line(finding) + why, READ, text, render.stub(text, finding.kind) + why)


async def _lessons(connection: Connection, project: Project, areas: list[str]):
    if not areas:
        return []
    rows = await connection.fetch(
        "SELECT slug FROM documents WHERE project_id = $1 AND kind = 'lesson' AND areas && $2::text[] ORDER BY slug",
        project.id,
        areas,
    )
    return [await get_doc(connection, project, row["slug"]) for row in rows]

