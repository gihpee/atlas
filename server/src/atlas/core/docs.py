"""Документы и разделы (DESIGN.md, раздел 4.2).

Документы `rule` меняются только по принятому решению,
документы `concept` — по принятому решению или по праву из брифа задачи исполнителя.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from atlas.core.actor import Actor, Project, Role
from atlas.core.errors import Invalid, NotFound
from atlas.core.projects import check_areas
from atlas.core.refs import DOC_SLUG, SECTION_SLUG, Kind, Ref, parse_kind, task
from atlas.core.resolve import existing
from atlas.core.rights import Action, require
from atlas.core.store import Connection, links_from, lock_version, record_event

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
DocSlug = Annotated[str, StringConstraints(pattern=rf"^{DOC_SLUG}$")]
SectionSlug = Annotated[str, StringConstraints(pattern=rf"^{SECTION_SLUG}$")]
DocKind = Literal["rule", "concept", "reference", "lesson"]

GRANTS = "grants"


class SectionInput(BaseModel):
    slug: SectionSlug
    heading: NonEmpty
    body: str | None = Field(None, description="Текст нового раздела. Текст существующего правится edit_section.")


class DocInput(BaseModel):
    slug: DocSlug = Field(description="Например concept/catalog или lessons/triton-compiler.")
    kind: DocKind
    title: NonEmpty
    areas: list[str] = Field(default_factory=list, description="Области кода; нужны урокам.")
    sections: list[SectionInput] = Field(default_factory=list, description="Разделы по порядку.")
    source: str | None = Field(None, description="Путь исходного документа при переносе.")


class SectionView(BaseModel):
    ref: str
    heading: str
    body: str
    version: int
    basis: str | None
    updated_at: datetime


class DocView(BaseModel):
    ref: str
    kind: DocKind
    title: str
    areas: list[str]
    version: int
    source: str | None
    sections: list[SectionView]


class SectionVersionView(BaseModel):
    version: int
    heading: str
    body: str
    basis: str | None
    human: str
    at: datetime


async def _doc_row(connection: Connection, project: Project, slug: str, lock: bool = False):
    return await connection.fetchrow(
        "SELECT * FROM documents WHERE project_id = $1 AND slug = $2" + (" FOR UPDATE" if lock else ""),
        project.id,
        slug,
    )


async def get_doc(connection: Connection, project: Project, slug: str) -> DocView:
    row = await _doc_row(connection, project, slug)
    if row is None:
        raise NotFound(f"Документа {slug} нет.")
    sections = await connection.fetch(
        "SELECT * FROM sections WHERE document_id = $1 AND removed_at IS NULL ORDER BY position", row["id"]
    )
    return DocView(
        ref=row["slug"],
        kind=row["kind"],
        title=row["title"],
        areas=row["areas"],
        version=row["version"],
        source=row["source"],
        sections=[_section_view(row["slug"], section) for section in sections],
    )


def _section_view(slug: str, row) -> SectionView:
    return SectionView(
        ref=f"{slug}#{row['slug']}",
        heading=row["heading"],
        body=row["body"],
        version=row["version"],
        basis=row["basis"],
        updated_at=row["updated_at"],
    )


async def get_section(connection: Connection, project: Project, ref: str) -> SectionView:
    parsed = parse_kind(ref, Kind.SECTION)
    row = await _section_row(connection, project, parsed)
    return _section_view(parsed.doc, row)


async def _section_row(connection: Connection, project: Project, ref: Ref, lock: bool = False):
    row = await connection.fetchrow(
        "SELECT s.* FROM sections s JOIN documents d ON d.id = s.document_id"
        " WHERE d.project_id = $1 AND d.slug = $2 AND s.slug = $3 AND s.removed_at IS NULL"
        + (" FOR UPDATE OF s" if lock else ""),
        project.id,
        ref.doc,
        ref.section,
    )
    if row is None:
        raise NotFound(f"Раздела {ref} нет.")
    return row


async def section_history(connection: Connection, project: Project, ref: str) -> list[SectionVersionView]:
    parsed = parse_kind(ref, Kind.SECTION)
    row = await _section_row(connection, project, parsed)
    versions = await connection.fetch(
        "SELECT v.*, h.name FROM section_versions v JOIN humans h ON h.id = v.human_id"
        " WHERE v.section_id = $1 ORDER BY v.version",
        row["id"],
    )
    return [
        SectionVersionView(
            version=v["version"], heading=v["heading"], body=v["body"], basis=v["basis"], human=v["name"], at=v["at"]
        )
        for v in versions
    ]


async def _canon_basis(connection: Connection, actor: Actor, kind: str, target: Ref, basis: str | None) -> str | None:
    """Проверяет право на правку документа вида `kind` и возвращает основание правки."""
    project = actor.project
    if kind in ("rule", "concept") and actor.role == Role.EXECUTOR:
        granted = kind == "concept" and await _granted(connection, actor, target)
        require(actor, Action.CONCEPT_EDIT if kind == "concept" else Action.RULE_EDIT, granted=granted)
        status = await connection.fetchval(
            "SELECT status FROM tasks WHERE project_id = $1 AND number = $2", project.id, actor.task_number
        )
        ref = task(project.key, actor.task_number)
        if status != "in_progress":
            raise Invalid(f"Право из брифа действует, пока задача {ref} in_progress, а она {status}.")
        return ref
    if kind in ("rule", "concept"):
        require(actor, Action.RULE_EDIT if kind == "rule" else Action.CONCEPT_EDIT)
        if not basis:
            raise Invalid(
                f"Документ {target.document} вида {kind} меняется только по принятому решению: "
                "указать basis — идентификатор решения, например LF-D-7."
            )
        decision = await existing(connection, project, basis, Kind.DECISION)
        status = await connection.fetchval(
            "SELECT status FROM decisions WHERE project_id = $1 AND number = $2", project.id, decision.number
        )
        if status != "accepted":
            raise Invalid(f"Решение {decision} в статусе {status}: правка канона идёт по принятому решению.")
        return str(decision)
    require(actor, Action.REFERENCE_EDIT)
    if basis:
        return str(await existing(connection, project, basis, Kind.DECISION, Kind.TASK))
    return None


async def _granted(connection: Connection, actor: Actor, target: Ref) -> bool:
    grants = {
        ref for ref, _ in await links_from(connection, actor.project.id, task(actor.project.key, actor.task_number), GRANTS)
    }
    return str(target) in grants or str(target.document) in grants


async def save_doc(
    connection: Connection, actor: Actor, data: DocInput, base_version: int | None = None, basis: str | None = None
) -> DocView:
    """Создаёт документ или меняет его заголовок, области и состав разделов."""
    project = actor.project
    target = Ref(Kind.DOC, doc=data.slug)
    await check_areas(connection, project, data.areas)
    row = await _doc_row(connection, project, data.slug, lock=True)
    if row is None:
        stored_basis = await _canon_basis(connection, actor, data.kind, target, basis)
        doc_id = await connection.fetchval(
            "INSERT INTO documents (project_id, slug, kind, title, areas, source) VALUES ($1, $2, $3, $4, $5, $6)"
            " RETURNING id",
            project.id,
            data.slug,
            data.kind,
            data.title,
            data.areas,
            data.source,
        )
        changes = await _save_sections(connection, actor, doc_id, data.sections, stored_basis, data.slug)
        await record_event(connection, actor, data.slug, "doc.created", {"kind": data.kind, "basis": stored_basis, **changes})
        return await get_doc(connection, project, data.slug)

    if row["kind"] != data.kind:
        raise Invalid(f"Документ {data.slug} вида {row['kind']}: вид документа не меняется.")
    stored_basis = await _canon_basis(connection, actor, row["kind"], target, basis)
    version = await lock_version(connection, "documents", row["id"], base_version, data.slug)
    await connection.execute(
        "UPDATE documents SET title = $2, areas = $3, source = $4, version = $5, updated_at = now() WHERE id = $1",
        row["id"],
        data.title,
        data.areas,
        data.source,
        version,
    )
    changes = await _save_sections(connection, actor, row["id"], data.sections, stored_basis, data.slug)
    await record_event(
        connection, actor, data.slug, "doc.structure_changed", {"version": version, "basis": stored_basis, **changes}
    )
    return await get_doc(connection, project, data.slug)


async def _save_sections(
    connection: Connection, actor: Actor, doc_id: int, sections: list[SectionInput], basis: str | None, slug: str
) -> dict[str, list[str]]:
    current = {row["slug"]: row for row in await connection.fetch("SELECT * FROM sections WHERE document_id = $1", doc_id)}
    seen: set[str] = set()
    added, renamed, removed = [], [], []
    for position, section in enumerate(sections):
        if section.slug in seen:
            raise Invalid(f"Раздел {slug}#{section.slug} указан дважды.")
        seen.add(section.slug)
        row = current.get(section.slug)
        if row is None:
            section_id = await connection.fetchval(
                "INSERT INTO sections (document_id, slug, position, heading, body, basis) VALUES ($1, $2, $3, $4, $5, $6)"
                " RETURNING id",
                doc_id,
                section.slug,
                position,
                section.heading,
                section.body or "",
                basis,
            )
            await _snapshot(connection, actor, section_id, 1, section.heading, section.body or "", basis)
            added.append(section.slug)
            continue
        restored = row["removed_at"] is not None
        if section.body is not None and not restored and section.body != row["body"]:
            raise Invalid(f"Текст существующего раздела {slug}#{section.slug} правится операцией edit_section.")
        heading_changed = row["heading"] != section.heading
        if restored or heading_changed:
            version = row["version"] + 1
            body = section.body if restored and section.body is not None else row["body"]
            await connection.execute(
                "UPDATE sections SET position = $2, heading = $3, body = $4, basis = $5, removed_at = NULL,"
                " version = $6, updated_at = now() WHERE id = $1",
                row["id"],
                position,
                section.heading,
                body,
                basis,
                version,
            )
            await _snapshot(connection, actor, row["id"], version, section.heading, body, basis)
            (added if restored else renamed).append(section.slug)
        elif row["position"] != position:
            await connection.execute("UPDATE sections SET position = $2 WHERE id = $1", row["id"], position)
    for section_slug, row in current.items():
        if section_slug not in seen and row["removed_at"] is None:
            await connection.execute("UPDATE sections SET removed_at = now() WHERE id = $1", row["id"])
            removed.append(section_slug)
    return {"added": added, "renamed": renamed, "removed": removed}


async def _snapshot(
    connection: Connection, actor: Actor, section_id: int, version: int, heading: str, body: str, basis: str | None
) -> None:
    await connection.execute(
        "INSERT INTO section_versions (section_id, version, heading, body, basis, human_id, session_id)"
        " VALUES ($1, $2, $3, $4, $5, $6, $7)",
        section_id,
        version,
        heading,
        body,
        basis,
        actor.human.id,
        actor.session_id,
    )


async def edit_section(
    connection: Connection,
    actor: Actor,
    ref: str,
    body: str,
    base_version: int | None,
    heading: str | None = None,
    basis: str | None = None,
) -> SectionView:
    """Правит текст раздела, при необходимости и заголовок."""
    project = actor.project
    target = parse_kind(ref, Kind.SECTION)
    kind = await connection.fetchval(
        "SELECT kind FROM documents WHERE project_id = $1 AND slug = $2", project.id, target.doc
    )
    if kind is None:
        raise NotFound(f"Документа {target.doc} нет.")
    stored_basis = await _canon_basis(connection, actor, kind, target, basis)
    row = await _section_row(connection, project, target, lock=True)
    version = await lock_version(connection, "sections", row["id"], base_version, str(target))
    new_heading = heading.strip() if heading and heading.strip() else row["heading"]
    await connection.execute(
        "UPDATE sections SET body = $2, heading = $3, basis = $4, version = $5, updated_at = now() WHERE id = $1",
        row["id"],
        body,
        new_heading,
        stored_basis,
        version,
    )
    await connection.execute("UPDATE documents SET updated_at = now() WHERE id = $1", row["document_id"])
    await _snapshot(connection, actor, row["id"], version, new_heading, body, stored_basis)
    await record_event(connection, actor, str(target), "section.edited", {"version": version, "basis": stored_basis})
    return await get_section(connection, project, str(target))


async def list_docs(connection: Connection, project: Project, kinds: list[str] | None = None) -> list[DocView]:
    rows = await connection.fetch(
        "SELECT slug FROM documents WHERE project_id = $1 AND ($2::text[] IS NULL OR kind = ANY($2)) ORDER BY slug",
        project.id,
        kinds,
    )
    return [await get_doc(connection, project, row["slug"]) for row in rows]
