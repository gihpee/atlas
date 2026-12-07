"""Решения (DESIGN.md, раздел 4.3).

Принятие фиксирует координатор с дословной цитатой владельца или сам владелец в интерфейсе.
Принятое решение не переписывается: пересмотр — новое решение со ссылкой «заменяет».
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from atlas.core.actor import Actor, Project, Role
from atlas.core.errors import Invalid, NotFound
from atlas.core.refs import Kind, numbered, parse_kind
from atlas.core.resolve import existing
from atlas.core.rights import Action, require
from atlas.core.store import Connection, add_link, links_from, links_to, lock_version, next_number, record_event, set_links

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
DecisionStatus = Literal["proposed", "accepted", "rejected", "superseded"]

AFFECTS = "affects"
USES_DECISION = "decision"


class OptionInput(BaseModel):
    text: NonEmpty
    rejected_because: str | None = Field(None, description="Причина отказа от варианта.")


class DecisionInput(BaseModel):
    title: NonEmpty
    question: NonEmpty = Field(description="Вопрос и контекст.")
    options: list[OptionInput] = Field(default_factory=list, description="Рассмотренные варианты.")
    choice: str | None = Field(None, description="Предлагаемый выбор.")
    default_choice: str | None = Field(None, description="Что делается, если владелец не ответил к нужному шагу.")
    affects: list[str] = Field(default_factory=list, description="Документы и разделы, которые решение меняет.")
    waits: list[str] = Field(default_factory=list, description="Задачи, которые ждут решения.")
    supersedes: str | None = Field(None, description="Принятое решение, которое это решение заменяет.")
    source: str | None = Field(None, description="Путь исходного документа при переносе.")


class DecisionView(BaseModel):
    ref: str
    title: str
    status: DecisionStatus
    question: str
    options: list[OptionInput]
    choice: str | None
    default_choice: str | None
    affects: list[str]
    waiting_tasks: list[str]
    supersedes: str | None
    superseded_by: str | None
    proposed_by: str
    resolved_by: str | None
    quote: str | None
    resolved_at: datetime | None
    source: str | None
    version: int
    created_at: datetime


async def _row(connection: Connection, project: Project, number: int, lock: bool = False):
    row = await connection.fetchrow(
        "SELECT * FROM decisions WHERE project_id = $1 AND number = $2" + (" FOR UPDATE" if lock else ""),
        project.id,
        number,
    )
    if row is None:
        raise NotFound(f"Решения {numbered(Kind.DECISION, project.key, number)} нет.")
    return row


async def get_decision(connection: Connection, project: Project, ref: str) -> DecisionView:
    parsed = parse_kind(ref, Kind.DECISION)
    row = await _row(connection, project, parsed.number)
    return await _view(connection, project, row)


async def _view(connection: Connection, project: Project, row) -> DecisionView:
    ref = numbered(Kind.DECISION, project.key, row["number"])

    async def name(human_id: int | None) -> str | None:
        return await connection.fetchval("SELECT name FROM humans WHERE id = $1", human_id) if human_id else None

    async def number_ref(decision_id: int | None) -> str | None:
        if decision_id is None:
            return None
        number = await connection.fetchval("SELECT number FROM decisions WHERE id = $1", decision_id)
        return numbered(Kind.DECISION, project.key, number)

    superseded_by = await connection.fetchval(
        "SELECT number FROM decisions WHERE supersedes = $1 AND status = 'accepted'", row["id"]
    )
    waiting = sorted({source.split("/")[0] for source in await links_to(connection, project.id, ref, USES_DECISION)})
    return DecisionView(
        ref=ref,
        title=row["title"],
        status=row["status"],
        question=row["question"],
        options=[OptionInput(**option) for option in row["options"]],
        choice=row["choice"],
        default_choice=row["default_choice"],
        affects=[target for target, _ in await links_from(connection, project.id, ref, AFFECTS)],
        waiting_tasks=waiting,
        supersedes=await number_ref(row["supersedes"]),
        superseded_by=numbered(Kind.DECISION, project.key, superseded_by) if superseded_by else None,
        proposed_by=await name(row["proposed_by_human"]),
        resolved_by=await name(row["resolved_by_human"]),
        quote=row["quote"],
        resolved_at=row["resolved_at"],
        source=row["source"],
        version=row["version"],
        created_at=row["created_at"],
    )


async def propose_decision(connection: Connection, actor: Actor, data: DecisionInput) -> DecisionView:
    require(actor, Action.DECISION_PROPOSE)
    project = actor.project
    supersedes_id = None
    if data.supersedes:
        old = await existing(connection, project, data.supersedes, Kind.DECISION)
        old_row = await _row(connection, project, old.number)
        if old_row["status"] != "accepted":
            raise Invalid(f"Заменить можно только принятое решение, а {old} в статусе {old_row['status']}.")
        supersedes_id = old_row["id"]
    affects = [str(await existing(connection, project, text, Kind.DOC, Kind.SECTION)) for text in data.affects]
    waits = [str(await existing(connection, project, text, Kind.TASK)) for text in data.waits]

    number = await next_number(connection, project.id, Kind.DECISION)
    ref = numbered(Kind.DECISION, project.key, number)
    await connection.execute(
        "INSERT INTO decisions (project_id, number, title, question, options, choice, default_choice, supersedes,"
        " proposed_by_human, proposed_by_session, source) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)",
        project.id,
        number,
        data.title,
        data.question,
        [option.model_dump() for option in data.options],
        data.choice,
        data.default_choice,
        supersedes_id,
        actor.human.id,
        actor.session_id,
        data.source,
    )
    await set_links(connection, project.id, ref, AFFECTS, affects)
    for task_ref in waits:
        await add_link(connection, project.id, task_ref, USES_DECISION, ref)
    await record_event(connection, actor, ref, "decision.proposed", {"title": data.title, "waits": waits})
    return await get_decision(connection, project, ref)


async def resolve_decision(
    connection: Connection,
    actor: Actor,
    ref: str,
    outcome: Literal["accept", "reject"],
    quote: str | None = None,
    choice: str | None = None,
    base_version: int | None = None,
) -> DecisionView:
    """Фиксирует ответ владельца на предложенное решение."""
    require(actor, Action.DECISION_RESOLVE)
    project = actor.project
    parsed = parse_kind(ref, Kind.DECISION)
    row = await _row(connection, project, parsed.number, lock=True)
    ref = str(parsed)
    if row["status"] != "proposed":
        raise Invalid(f"Решение {ref} в статусе {row['status']}: фиксируется только предложенное решение.")
    quote = quote.strip() if quote else None
    if actor.role == Role.COORDINATOR and not quote:
        raise Invalid("Нужна quote — дословная цитата владельца, которой он принял или отклонил решение.")
    version = await lock_version(connection, "decisions", row["id"], base_version or row["version"], ref)

    final_choice = None
    if outcome == "accept":
        final_choice = (choice or "").strip() or row["choice"] or row["default_choice"]
        if not final_choice:
            raise Invalid(f"У решения {ref} нет выбора: указать choice.")
    status = "accepted" if outcome == "accept" else "rejected"
    await connection.execute(
        "UPDATE decisions SET status = $2, choice = coalesce($3, choice), resolved_by_human = $4,"
        " resolved_by_session = $5, quote = $6, resolved_at = now(), version = $7, updated_at = now() WHERE id = $1",
        row["id"],
        status,
        final_choice,
        actor.human.id,
        actor.session_id,
        quote,
        version,
    )
    await record_event(connection, actor, ref, "decision.resolved", {"outcome": outcome, "quote": quote})
    if status == "accepted" and row["supersedes"] is not None:
        old = await connection.fetchrow(
            "UPDATE decisions SET status = 'superseded', version = version + 1, updated_at = now()"
            " WHERE id = $1 RETURNING number",
            row["supersedes"],
        )
        old_ref = numbered(Kind.DECISION, project.key, old["number"])
        await record_event(connection, actor, old_ref, "decision.superseded", {"by": ref})
    return await get_decision(connection, project, ref)


async def list_decisions(
    connection: Connection, project: Project, statuses: list[str] | None = None, resolved_since: datetime | None = None
) -> list[DecisionView]:
    rows = await connection.fetch(
        "SELECT * FROM decisions WHERE project_id = $1 AND ($2::text[] IS NULL OR status = ANY($2))"
        " AND ($3::timestamptz IS NULL OR resolved_at > $3) ORDER BY number",
        project.id,
        statuses,
        resolved_since,
    )
    return [await _view(connection, project, row) for row in rows]
