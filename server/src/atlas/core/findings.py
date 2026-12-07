"""Разбор находок (DESIGN.md, раздел 4.7).

Находка превращается в решение, отложенное, урок или задачу либо отклоняется с причиной.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, ValidationError

from atlas.core.actor import Actor, Project
from atlas.core.decisions import DecisionInput, propose_decision
from atlas.core.deferred import DeferredInput, save_deferred
from atlas.core.docs import DocInput, DocSlug, SectionInput, save_doc
from atlas.core.errors import Invalid, NotFound
from atlas.core.refs import Kind, parse_kind
from atlas.core.rights import Action, require
from atlas.core.store import Connection, add_link, record_event
from atlas.core.tasks import FindingView, TaskInput, finding_view, save_task

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TriageInto = Literal["decision", "deferred", "lesson", "task", "dismiss"]

CONVERTED_TO = "converted_to"


class LessonInput(BaseModel):
    slug: DocSlug = Field(description="Например lessons/task-file-size-limit.")
    title: NonEmpty
    areas: list[str] = Field(default_factory=list, description="Области кода, к которым относится урок.")
    body: NonEmpty = Field(description="Что случилось, почему, чего стоило, как избежать.")


async def get_finding(connection: Connection, project: Project, ref: str) -> FindingView:
    parsed = parse_kind(ref, Kind.FINDING)
    row = await connection.fetchrow(
        "SELECT * FROM findings WHERE project_id = $1 AND number = $2", project.id, parsed.number
    )
    if row is None:
        raise NotFound(f"Находки {parsed} нет.")
    return finding_view(project, row)


def _payload(model: type[BaseModel], payload: dict[str, Any] | None, into: str) -> Any:
    try:
        return model.model_validate(payload or {})
    except ValidationError as error:
        raise Invalid(f"payload для into={into} не подходит: {error}") from error


async def triage(
    connection: Connection,
    actor: Actor,
    ref: str,
    into: TriageInto,
    payload: dict[str, Any] | None = None,
    reason: str | None = None,
) -> FindingView:
    """Разбирает открытую находку.

    `payload` — поля создаваемой сущности: DecisionInput, DeferredInput, LessonInput или TaskInput.
    Для `dismiss` нужна `reason`.
    """
    require(actor, Action.FINDING_TRIAGE)
    project = actor.project
    parsed = parse_kind(ref, Kind.FINDING)
    ref = str(parsed)
    row = await connection.fetchrow(
        "SELECT * FROM findings WHERE project_id = $1 AND number = $2 FOR UPDATE", project.id, parsed.number
    )
    if row is None:
        raise NotFound(f"Находки {ref} нет.")
    if row["status"] != "open":
        raise Invalid(f"Находка {ref} в статусе {row['status']}: разбирается только открытая находка.")

    if into == "dismiss":
        if not (reason or "").strip():
            raise Invalid("Для into=dismiss нужна reason — почему находка отклонена.")
        status, resolution = "dismissed", reason.strip()
    else:
        if into == "decision":
            created = (await propose_decision(connection, actor, _payload(DecisionInput, payload, into))).ref
        elif into == "deferred":
            created = (await save_deferred(connection, actor, _payload(DeferredInput, payload, into))).ref
        elif into == "task":
            created = (await save_task(connection, actor, _payload(TaskInput, payload, into))).ref
        else:
            lesson = _payload(LessonInput, payload, into)
            doc = DocInput(
                slug=lesson.slug,
                kind="lesson",
                title=lesson.title,
                areas=lesson.areas,
                sections=[SectionInput(slug="text", heading=lesson.title, body=lesson.body)],
            )
            created = (await save_doc(connection, actor, doc, basis=None)).ref
        status, resolution = "converted", created
        await add_link(connection, project.id, ref, CONVERTED_TO, created)

    await connection.execute(
        "UPDATE findings SET status = $2, resolution = $3, version = version + 1, updated_at = now() WHERE id = $1",
        row["id"],
        status,
        resolution,
    )
    await record_event(connection, actor, ref, "finding.triaged", {"into": into, "resolution": resolution})
    return await get_finding(connection, project, ref)
