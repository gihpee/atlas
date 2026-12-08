"""Задачи: бриф, шаги, жизненный цикл, отчёты, ревью и находки (DESIGN.md, разделы 4.4–4.7 и 6)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from atlas.core.actor import Actor, Project, Role
from atlas.core.errors import Invalid, NotFound
from atlas.core.projects import check_areas
from atlas.core.refs import Kind, Ref, numbered, parse_kind, task
from atlas.core.resolve import document_kind, existing
from atlas.core.rights import Action, require
from atlas.core.store import (
    Connection,
    links_from,
    lock_version,
    next_number,
    record_event,
    set_links,
)

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

TaskStatus = Literal["draft", "ready", "in_progress", "submitted", "deployed", "accepted", "cancelled"]
StepStatus = Literal["pending", "in_progress", "done", "skipped"]
FindingKind = Literal["error", "discrepancy", "question", "idea", "lesson"]
Severity = Literal["critical", "major", "minor"]

# Виды связей задачи.
READS = "reads"
USES_DECISION = "decision"
DEPENDS_ON = "depends_on"
GRANTS = "grants"

CLOSED = ("accepted", "cancelled")

# Переходы, которые делает move_task (DESIGN.md, раздел 6).
_MOVES: dict[str, set[str]] = {
    "draft": {"ready", "cancelled"},
    "ready": {"draft", "cancelled"},
    "in_progress": {"cancelled"},
    "submitted": {"cancelled"},
    "deployed": {"cancelled"},
    "cancelled": {"draft"},
    "accepted": set(),
}

_BRIEF_FIELDS = (
    "title",
    "goal",
    "terms",
    "current_state",
    "current_state_as_of",
    "drafts",
    "work",
    "out_of_scope",
    "checks",
    "acceptance",
    "areas",
    "source",
)


class ReadItem(BaseModel):
    ref: NonEmpty = Field(description="Документ, раздел, решение, отложенное, задача или находка.")
    note: str | None = Field(None, description="Зачем читать.")


class StepInput(BaseModel):
    number: int | None = Field(None, description="Номер существующего шага; пусто — новый шаг.")
    title: NonEmpty
    decisions: list[str] = Field(default_factory=list, description="Решения, которых ждёт этот шаг.")


class TaskInput(BaseModel):
    """Бриф задачи по шаблону заданий."""

    title: NonEmpty
    goal: NonEmpty = Field(description="Что должно получиться.")
    work: NonEmpty = Field(description="Что сделать.")
    checks: NonEmpty = Field(description="Проверка до сдачи: тесты, ревью диффа.")
    read: list[ReadItem] = Field(default_factory=list, description="Что прочитать.")
    terms: str | None = Field(None, description="Что добавить или изменить в глоссарии.")
    current_state: str | None = Field(None, description="Что есть сейчас.")
    current_state_as_of: date | None = Field(None, description="Дата проверки «что есть сейчас».")
    decisions: list[str] = Field(default_factory=list, description="Решения, на которых стоит задача.")
    drafts: str | None = Field(None, description="Черновики договоров, форматов, схем.")
    out_of_scope: str | None = Field(None, description="Что не входит.")
    acceptance: str | None = Field(None, description="Сценарии приёмки на стенде.")
    steps: list[StepInput] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list, description="Области кода проекта.")
    depends_on: list[str] = Field(default_factory=list, description="Задачи, которые должны быть приняты раньше.")
    grants: list[str] = Field(
        default_factory=list, description="Документы и разделы concept, которые исполнитель может править."
    )
    source: str | None = Field(None, description="Путь исходного документа при переносе.")


class FindingInput(BaseModel):
    kind: FindingKind
    severity: Severity | None = Field(None, description="Обязательна для error и discrepancy.")
    text: NonEmpty

    @model_validator(mode="after")
    def _severity(self) -> FindingInput:
        needs = self.kind in ("error", "discrepancy")
        if needs and self.severity is None:
            raise ValueError(f"Находке вида {self.kind} нужна severity: critical, major или minor.")
        if not needs and self.severity is not None:
            raise ValueError(f"У находки вида {self.kind} severity не указывается.")
        return self


class ReportInput(BaseModel):
    done: NonEmpty = Field(description="Что сделано.")
    not_done: str | None = Field(None, description="Что не сделано и почему.")
    checks: NonEmpty = Field(description="Какие проверки выполнены и с каким итогом.")
    findings: list[FindingInput] = Field(default_factory=list)


class ReviewInput(BaseModel):
    round: int = Field(description="Круг задачи, который проверяется.")
    kind: Literal["code", "acceptance"]
    verdict: Literal["accept", "changes"]
    summary: NonEmpty = Field(description="Итог ревью.")
    findings: list[FindingInput] = Field(default_factory=list)
    fixed: list[str] = Field(default_factory=list, description="Находки прошлых кругов, исправление которых подтверждено.")
    fix_plan: str | None = Field(None, description="Порядок исправлений: план следующего круга.")


class DecisionBrief(BaseModel):
    ref: str
    title: str
    status: str


class StepView(BaseModel):
    number: int
    title: str
    status: StepStatus
    note: str | None
    version: int
    decisions: list[str]


class FindingView(BaseModel):
    ref: str
    round: int
    source: Literal["report", "review"]
    kind: FindingKind
    severity: Severity | None
    text: str
    status: str
    resolution: str | None
    version: int


class ReportView(BaseModel):
    round: int
    done: str
    not_done: str | None
    checks: str
    created_at: datetime


class ReviewView(BaseModel):
    round: int
    kind: str
    verdict: str
    summary: str
    fix_plan: str | None
    created_at: datetime


class TaskCard(BaseModel):
    """Строка доски."""

    ref: str
    title: str
    status: TaskStatus
    round: int
    areas: list[str]
    blocked: list[str]


class TaskView(TaskCard):
    version: int
    goal: str
    terms: str | None
    current_state: str | None
    current_state_as_of: date | None
    drafts: str | None
    work: str
    out_of_scope: str | None
    checks: str
    acceptance: str | None
    read: list[ReadItem]
    decisions: list[DecisionBrief]
    steps: list[StepView]
    depends_on: list[str]
    grants: list[str]
    source: str | None
    reports: list[ReportView]
    reviews: list[ReviewView]
    findings: list[FindingView]
    created_at: datetime
    updated_at: datetime


# Чтение


async def task_row(connection: Connection, project: Project, number: int, lock: bool = False):
    row = await connection.fetchrow(
        "SELECT * FROM tasks WHERE project_id = $1 AND number = $2" + (" FOR UPDATE" if lock else ""),
        project.id,
        number,
    )
    if row is None:
        raise NotFound(f"Задачи {task(project.key, number)} нет.")
    return row


def _number(actor_or_project: Actor | Project, text: str) -> int:
    project = actor_or_project.project if isinstance(actor_or_project, Actor) else actor_or_project
    ref = parse_kind(text, Kind.TASK)
    if ref.project != project.key:
        raise Invalid(f"{ref} не из проекта {project.key}.")
    return ref.number


async def get_task(connection: Connection, project: Project, ref: str) -> TaskView:
    row = await task_row(connection, project, _number(project, ref))
    return await _view(connection, project, row)


async def list_tasks(connection: Connection, project: Project, statuses: list[str] | None = None) -> list[TaskCard]:
    rows = await connection.fetch(
        "SELECT * FROM tasks WHERE project_id = $1 AND ($2::text[] IS NULL OR status = ANY($2)) ORDER BY number",
        project.id,
        statuses,
    )
    return [
        TaskCard(
            ref=task(project.key, row["number"]),
            title=row["title"],
            status=row["status"],
            round=row["round"],
            areas=row["areas"],
            blocked=await blocked_reasons(connection, project, row),
        )
        for row in rows
    ]


async def _steps(connection: Connection, project: Project, row) -> list[StepView]:
    steps = await connection.fetch(
        "SELECT * FROM task_steps WHERE task_id = $1 AND removed_at IS NULL ORDER BY position", row["id"]
    )
    ref = task(project.key, row["number"])
    return [
        StepView(
            number=step["number"],
            title=step["title"],
            status=step["status"],
            note=step["note"],
            version=step["version"],
            decisions=[target for target, _ in await links_from(connection, project.id, _step_key(ref, step["number"]), USES_DECISION)],
        )
        for step in steps
    ]


async def _decision_briefs(connection: Connection, project: Project, refs: list[str]) -> list[DecisionBrief]:
    briefs = []
    for text in refs:
        number = parse_kind(text, Kind.DECISION).number
        decision = await connection.fetchrow(
            "SELECT title, status FROM decisions WHERE project_id = $1 AND number = $2", project.id, number
        )
        if decision:
            briefs.append(DecisionBrief(ref=text, title=decision["title"], status=decision["status"]))
    return briefs


async def blocked_reasons(connection: Connection, project: Project, row) -> list[str]:
    """Почему задача заблокирована: ждёт решения или другой задачи."""
    if row["status"] in CLOSED:
        return []
    ref = task(project.key, row["number"])
    reasons = []
    for brief in await _decision_briefs(connection, project, [t for t, _ in await links_from(connection, project.id, ref, USES_DECISION)]):
        if brief.status == "proposed":
            reasons.append(f"ждёт решения {brief.ref} «{brief.title}»")
    next_step = await connection.fetchval(
        "SELECT number FROM task_steps WHERE task_id = $1 AND removed_at IS NULL AND status IN ('pending', 'in_progress')"
        " ORDER BY position LIMIT 1",
        row["id"],
    )
    if next_step is not None:
        step_refs = [t for t, _ in await links_from(connection, project.id, _step_key(ref, next_step), USES_DECISION)]
        for brief in await _decision_briefs(connection, project, step_refs):
            if brief.status == "proposed":
                reasons.append(f"шаг {next_step} ждёт решения {brief.ref} «{brief.title}»")
    for dependency, _ in await links_from(connection, project.id, ref, DEPENDS_ON):
        status = await connection.fetchval(
            "SELECT status FROM tasks WHERE project_id = $1 AND number = $2",
            project.id,
            parse_kind(dependency, Kind.TASK).number,
        )
        if status != "accepted":
            reasons.append(f"ждёт задачу {dependency} ({status})")
    return reasons


async def _view(connection: Connection, project: Project, row) -> TaskView:
    ref = task(project.key, row["number"])
    decision_refs = [t for t, _ in await links_from(connection, project.id, ref, USES_DECISION)]
    reports = await connection.fetch("SELECT * FROM reports WHERE task_id = $1 ORDER BY id", row["id"])
    reviews = await connection.fetch("SELECT * FROM reviews WHERE task_id = $1 ORDER BY id", row["id"])
    findings = await connection.fetch("SELECT * FROM findings WHERE task_id = $1 ORDER BY number", row["id"])
    return TaskView(
        ref=ref,
        title=row["title"],
        status=row["status"],
        round=row["round"],
        areas=row["areas"],
        blocked=await blocked_reasons(connection, project, row),
        version=row["version"],
        goal=row["goal"],
        terms=row["terms"],
        current_state=row["current_state"],
        current_state_as_of=row["current_state_as_of"],
        drafts=row["drafts"],
        work=row["work"],
        out_of_scope=row["out_of_scope"],
        checks=row["checks"],
        acceptance=row["acceptance"],
        read=[ReadItem(ref=t, note=n) for t, n in await links_from(connection, project.id, ref, READS)],
        decisions=await _decision_briefs(connection, project, decision_refs),
        steps=await _steps(connection, project, row),
        depends_on=[t for t, _ in await links_from(connection, project.id, ref, DEPENDS_ON)],
        grants=[t for t, _ in await links_from(connection, project.id, ref, GRANTS)],
        source=row["source"],
        reports=[ReportView(**{k: r[k] for k in ReportView.model_fields}) for r in reports],
        reviews=[ReviewView(**{k: r[k] for k in ReviewView.model_fields}) for r in reviews],
        findings=[finding_view(project, f) for f in findings],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def finding_view(project: Project, row) -> FindingView:
    return FindingView(
        ref=numbered(Kind.FINDING, project.key, row["number"]),
        round=row["round"],
        source="report" if row["report_id"] else "review",
        kind=row["kind"],
        severity=row["severity"],
        text=row["text"],
        status=row["status"],
        resolution=row["resolution"],
        version=row["version"],
    )


def _step_key(task_ref: str, number: int) -> str:
    return f"{task_ref}/{number}"


# Бриф


async def save_task(
    connection: Connection, actor: Actor, data: TaskInput, ref: str | None = None, base_version: int | None = None
) -> TaskView:
    """Создаёт задачу в статусе draft или правит бриф и шаги существующей."""
    require(actor, Action.TASK_EDIT)
    project = actor.project
    await check_areas(connection, project, data.areas)

    if ref is None:
        number = await next_number(connection, project.id, Kind.TASK)
        ref = task(project.key, number)
        task_id = await connection.fetchval(
            "INSERT INTO tasks (project_id, number, title, goal, terms, current_state, current_state_as_of, drafts,"
            " work, out_of_scope, checks, acceptance, areas, source)"
            " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14) RETURNING id",
            project.id,
            number,
            *(getattr(data, field) for field in _BRIEF_FIELDS),
        )
        await _save_links(connection, actor, ref, number, data)
        await _save_steps(connection, actor, ref, task_id, data.steps)
        await record_event(connection, actor, ref, "task.created", {"title": data.title})
    else:
        number = _number(actor, ref)
        row = await task_row(connection, project, number, lock=True)
        ref = task(project.key, number)
        if row["status"] in CLOSED:
            raise Invalid(f"Задача {ref} в статусе {row['status']}: бриф закрытой задачи не правится.")
        version = await lock_version(connection, "tasks", row["id"], base_version, ref)
        changed = [field for field in _BRIEF_FIELDS if row[field] != getattr(data, field)]
        await connection.execute(
            "UPDATE tasks SET title = $2, goal = $3, terms = $4, current_state = $5, current_state_as_of = $6,"
            " drafts = $7, work = $8, out_of_scope = $9, checks = $10, acceptance = $11, areas = $12, source = $13,"
            " version = $14, updated_at = now() WHERE id = $1",
            row["id"],
            *(getattr(data, field) for field in _BRIEF_FIELDS),
            version,
        )
        await _save_links(connection, actor, ref, number, data)
        await _save_steps(connection, actor, ref, row["id"], data.steps)
        await record_event(connection, actor, ref, "task.brief_edited", {"fields": changed, "version": version})
    return await get_task(connection, project, ref)


async def _save_links(connection: Connection, actor: Actor, ref: str, number: int, data: TaskInput) -> None:
    project = actor.project

    async def field(name: str, text: str, *kinds: Kind) -> Ref:
        try:
            return await existing(connection, project, text, *kinds)
        except (Invalid, NotFound) as error:
            raise type(error)(f"Поле {name}: {error.message}") from error

    reads = [(str(await field("read", item.ref)), item.note) for item in data.read]
    decisions = [str(await field("decisions", text, Kind.DECISION)) for text in data.decisions]
    depends = []
    for text in data.depends_on:
        dependency = await field("depends_on", text, Kind.TASK)
        if dependency.number == number:
            raise Invalid(f"Задача {ref} не может зависеть от самой себя.")
        depends.append(str(dependency))
    grants = []
    for text in data.grants:
        target = await field("grants", text, Kind.DOC, Kind.SECTION)
        if await document_kind(connection, project, target) != "concept":
            raise Invalid(f"Право выдаётся только на документы concept, а {target} — нет.")
        grants.append(str(target))
    await set_links(connection, project.id, ref, READS, reads)
    await set_links(connection, project.id, ref, USES_DECISION, decisions)
    await set_links(connection, project.id, ref, DEPENDS_ON, depends)
    await set_links(connection, project.id, ref, GRANTS, grants)


async def _save_steps(connection: Connection, actor: Actor, ref: str, task_id: int, steps: list[StepInput]) -> None:
    project = actor.project
    current = {
        row["number"]: row
        for row in await connection.fetch("SELECT * FROM task_steps WHERE task_id = $1 AND removed_at IS NULL", task_id)
    }
    last = await connection.fetchval("SELECT coalesce(max(number), 0) FROM task_steps WHERE task_id = $1", task_id)
    kept = set()
    for position, step in enumerate(steps):
        if step.number is None:
            last += 1
            number = last
            await connection.execute(
                "INSERT INTO task_steps (task_id, number, position, title) VALUES ($1, $2, $3, $4)",
                task_id,
                number,
                position,
                step.title,
            )
        else:
            number = step.number
            row = current.get(number)
            if row is None:
                raise Invalid(f"У задачи {ref} нет шага {number}. Новый шаг указывается без number.")
            if number in kept:
                raise Invalid(f"Шаг {number} указан дважды.")
            if row["title"] != step.title or row["position"] != position:
                await connection.execute(
                    "UPDATE task_steps SET title = $2, position = $3, version = version + 1, updated_at = now()"
                    " WHERE id = $1",
                    row["id"],
                    step.title,
                    position,
                )
        kept.add(number)
        decisions = [str(await existing(connection, project, text, Kind.DECISION)) for text in step.decisions]
        await set_links(connection, project.id, _step_key(ref, number), USES_DECISION, decisions)
    for number, row in current.items():
        if number in kept:
            continue
        if row["status"] != "pending":
            raise Invalid(f"Шаг {number} задачи {ref} в статусе {row['status']}: убрать можно только шаг pending.")
        await connection.execute("UPDATE task_steps SET removed_at = now() WHERE id = $1", row["id"])
        await set_links(connection, project.id, _step_key(ref, number), USES_DECISION, [])


# Доска


async def move_task(connection: Connection, actor: Actor, ref: str, status: TaskStatus) -> TaskView:
    """Переводит задачу между draft, ready и cancelled."""
    require(actor, Action.TASK_EDIT)
    number = _number(actor, ref)
    row = await task_row(connection, actor.project, number, lock=True)
    ref = task(actor.project.key, number)
    current = row["status"]
    if status not in _MOVES[current]:
        allowed = ", ".join(sorted(_MOVES[current])) or "нет"
        raise Invalid(
            f"move_task не переводит {ref} из {current} в {status}; отсюда можно: {allowed}. "
            "Остальные переходы делают start_session, submit_report, submit_review и record_deploy."
        )
    await set_status(connection, actor, row, ref, status)
    return await get_task(connection, actor.project, ref)


async def set_status(connection: Connection, actor: Actor, row, ref: str, status: str, round: int | None = None) -> None:
    await connection.execute(
        "UPDATE tasks SET status = $2, round = coalesce($3, round), updated_at = now() WHERE id = $1",
        row["id"],
        status,
        round,
    )
    await record_event(connection, actor, ref, "task.status_changed", {"from": row["status"], "to": status})


# Ход работы


async def update_step(
    connection: Connection,
    actor: Actor,
    ref: str,
    step: int,
    status: StepStatus | None = None,
    note: str | None = None,
    base_version: int | None = None,
) -> StepView:
    """Отмечает статус шага и заметку. base_version необязательна: без неё правка не сверяется."""
    number = _number(actor, ref)
    require(actor, Action.STEP_UPDATE, task_number=number)
    row = await task_row(connection, actor.project, number, lock=True)
    ref = task(actor.project.key, number)
    if actor.role == Role.EXECUTOR and row["status"] != "in_progress":
        raise Invalid(f"Задача {ref} в статусе {row['status']}: шаги отмечаются, пока задача in_progress.")
    if row["status"] in CLOSED:
        raise Invalid(f"Задача {ref} закрыта ({row['status']}).")
    step_row = await connection.fetchrow(
        "SELECT * FROM task_steps WHERE task_id = $1 AND number = $2 AND removed_at IS NULL", row["id"], step
    )
    if step_row is None:
        raise NotFound(f"У задачи {ref} нет шага {step}.")
    if status is None and note is None:
        raise Invalid("Нужен status или note.")
    step_ref = f"{ref}, шаг {step}"
    if base_version is not None:
        version = await lock_version(connection, "task_steps", step_row["id"], base_version, step_ref)
    else:
        version = step_row["version"] + 1
    await connection.execute(
        "UPDATE task_steps SET status = coalesce($2, status), note = coalesce($3, note), session_id = coalesce($4, session_id),"
        " version = $5, updated_at = now() WHERE id = $1",
        step_row["id"],
        status,
        note,
        actor.session_id,
        version,
    )
    await record_event(
        connection, actor, ref, "step.updated", {"step": step, "status": status, "note": note is not None}
    )
    updated = await _steps(connection, actor.project, row)
    return next(item for item in updated if item.number == step)


async def _add_findings(
    connection: Connection,
    actor: Actor,
    row,
    findings: list[FindingInput],
    report_id: int | None = None,
    review_id: int | None = None,
) -> list[str]:
    refs = []
    for finding in findings:
        number = await next_number(connection, actor.project.id, Kind.FINDING)
        await connection.execute(
            "INSERT INTO findings (project_id, number, task_id, round, report_id, review_id, kind, severity, text)"
            " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
            actor.project.id,
            number,
            row["id"],
            row["round"],
            report_id,
            review_id,
            finding.kind,
            finding.severity,
            finding.text,
        )
        refs.append(numbered(Kind.FINDING, actor.project.key, number))
    return refs


async def submit_report(connection: Connection, actor: Actor, ref: str, report: ReportInput) -> TaskView:
    """Сдаёт отчёт круга: задача переходит в submitted."""
    number = _number(actor, ref)
    require(actor, Action.REPORT_SUBMIT, task_number=number)
    row = await task_row(connection, actor.project, number, lock=True)
    ref = task(actor.project.key, number)
    if row["status"] != "in_progress":
        raise Invalid(f"Задача {ref} в статусе {row['status']}: отчёт сдаётся, пока задача in_progress.")
    report_id = await connection.fetchval(
        "INSERT INTO reports (task_id, round, human_id, session_id, done, not_done, checks)"
        " VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id",
        row["id"],
        row["round"],
        actor.human.id,
        actor.session_id,
        report.done,
        report.not_done,
        report.checks,
    )
    findings = await _add_findings(connection, actor, row, report.findings, report_id=report_id)
    await record_event(connection, actor, ref, "report.submitted", {"round": row["round"], "findings": findings})
    await set_status(connection, actor, row, ref, "submitted")
    return await get_task(connection, actor.project, ref)


async def submit_review(connection: Connection, actor: Actor, ref: str, review: ReviewInput) -> TaskView:
    """Записывает ревью: accept — задача принята, changes — следующий круг."""
    number = _number(actor, ref)
    require(actor, Action.REVIEW_SUBMIT, task_number=number)
    row = await task_row(connection, actor.project, number, lock=True)
    ref = task(actor.project.key, number)
    if row["status"] not in ("submitted", "deployed"):
        raise Invalid(f"Задача {ref} в статусе {row['status']}: ревью пишется, когда задача submitted или deployed.")
    if review.round != row["round"]:
        raise Invalid(f"Задача {ref} на круге {row['round']}, а ревью указано для круга {review.round}.")

    fixed = []
    for text in review.fixed:
        finding = parse_kind(text, Kind.FINDING)
        updated = await connection.fetchval(
            "UPDATE findings SET status = 'fixed', version = version + 1, updated_at = now()"
            " WHERE project_id = $1 AND number = $2 AND task_id = $3 AND status = 'open' RETURNING number",
            actor.project.id,
            finding.number,
            row["id"],
        )
        if updated is None:
            raise Invalid(f"{finding} — не открытая находка задачи {ref}.")
        fixed.append(str(finding))

    review_id = await connection.fetchval(
        "INSERT INTO reviews (task_id, round, kind, verdict, summary, fix_plan, human_id, session_id)"
        " VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING id",
        row["id"],
        row["round"],
        review.kind,
        review.verdict,
        review.summary,
        review.fix_plan,
        actor.human.id,
        actor.session_id,
    )
    findings = await _add_findings(connection, actor, row, review.findings, review_id=review_id)
    await record_event(
        connection,
        actor,
        ref,
        "review.submitted",
        {"round": row["round"], "kind": review.kind, "verdict": review.verdict, "findings": findings, "fixed": fixed},
    )
    if review.verdict == "accept":
        await set_status(connection, actor, row, ref, "accepted")
    else:
        await set_status(connection, actor, row, ref, "in_progress", round=row["round"] + 1)
        await record_event(connection, actor, ref, "task.round_started", {"round": row["round"] + 1})
    return await get_task(connection, actor.project, ref)


async def open_findings(connection: Connection, project: Project, ref: str) -> list[FindingView]:
    row = await task_row(connection, project, _number(project, ref))
    rows = await connection.fetch(
        "SELECT * FROM findings WHERE task_id = $1 AND status = 'open' ORDER BY number", row["id"]
    )
    return [finding_view(project, finding) for finding in rows]
