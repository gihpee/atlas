"""Проверка, что сущность по идентификатору существует в проекте."""

from __future__ import annotations

from atlas.core.actor import Project
from atlas.core.errors import Invalid, NotFound
from atlas.core.refs import Kind, Ref, parse
from atlas.core.store import Connection

_NUMBERED_TABLES = {
    Kind.TASK: "tasks",
    Kind.DECISION: "decisions",
    Kind.DEFERRED: "deferred",
    Kind.FINDING: "findings",
}

_NAMES = {
    Kind.TASK: "Задачи",
    Kind.DECISION: "Решения",
    Kind.DEFERRED: "Отложенного",
    Kind.FINDING: "Находки",
    Kind.DOC: "Документа",
    Kind.SECTION: "Раздела",
}


async def existing(connection: Connection, project: Project, text: str, *kinds: Kind) -> Ref:
    """Разбирает идентификатор и проверяет, что сущность есть в проекте.

    `kinds` ограничивает допустимые виды; пусто — любой вид.
    """
    ref = parse(text)
    if kinds and ref.kind not in kinds:
        expected = ", ".join(kind.value for kind in kinds)
        raise Invalid(f"«{text}» — это {ref.kind.value}, а здесь нужен вид: {expected}.")
    if ref.project is not None and ref.project != project.key:
        raise Invalid(f"{ref} не из проекта {project.key}.")
    if not await _exists(connection, project, ref):
        raise NotFound(f"{_NAMES[ref.kind]} {ref} нет.")
    return ref


async def _exists(connection: Connection, project: Project, ref: Ref) -> bool:
    if ref.kind in _NUMBERED_TABLES:
        table = _NUMBERED_TABLES[ref.kind]
        return await connection.fetchval(
            f"SELECT EXISTS (SELECT 1 FROM {table} WHERE project_id = $1 AND number = $2)", project.id, ref.number
        )
    if ref.kind == Kind.DOC:
        return await connection.fetchval(
            "SELECT EXISTS (SELECT 1 FROM documents WHERE project_id = $1 AND slug = $2)", project.id, ref.doc
        )
    return await connection.fetchval(
        "SELECT EXISTS (SELECT 1 FROM sections s JOIN documents d ON d.id = s.document_id"
        " WHERE d.project_id = $1 AND d.slug = $2 AND s.slug = $3 AND s.removed_at IS NULL)",
        project.id,
        ref.doc,
        ref.section,
    )


async def document_kind(connection: Connection, project: Project, ref: Ref) -> str | None:
    return await connection.fetchval(
        "SELECT kind FROM documents WHERE project_id = $1 AND slug = $2", project.id, ref.document.doc
    )
