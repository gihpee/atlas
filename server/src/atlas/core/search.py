"""Текстовый поиск по разделам, документам, задачам, решениям, отложенному и находкам."""

from __future__ import annotations

from pydantic import BaseModel

from atlas.core.actor import Project
from atlas.core.errors import Invalid
from atlas.core.store import Connection

SEARCH_KINDS = ("task", "decision", "deferred", "finding", "doc")

_HEADLINE = "'MaxWords=30, MinWords=10, MaxFragments=2, FragmentDelimiter=\" … \", StartSel=**, StopSel=**'"

# Каждая часть: вид, идентификатор, заголовок, статус, текст для выдержки, вектор.
_PARTS = {
    "task": """
        SELECT 'task' AS kind, $3::text || '-' || number AS ref, title, status,
               goal || E'\\n' || work AS body, search
        FROM tasks WHERE project_id = $1""",
    "decision": """
        SELECT 'decision', $3::text || '-D-' || number, title, status,
               question || E'\\n' || coalesce(choice, ''), search
        FROM decisions WHERE project_id = $1""",
    "deferred": """
        SELECT 'deferred', $3::text || '-B-' || number, title, status,
               concat_ws(E'\\n', now, concern, why_not_now, return_when), search
        FROM deferred WHERE project_id = $1""",
    "finding": """
        SELECT 'finding', $3::text || '-F-' || f.number, left(f.text, 80), f.status,
               f.text, f.search
        FROM findings f WHERE f.project_id = $1""",
    "doc": """
        SELECT 'doc', slug, title, kind, title, search
        FROM documents WHERE project_id = $1
        UNION ALL
        SELECT 'section', d.slug || '#' || s.slug, d.title || ' / ' || s.heading, d.kind,
               s.body, s.search
        FROM sections s JOIN documents d ON d.id = s.document_id
        WHERE d.project_id = $1 AND s.removed_at IS NULL""",
}


class Hit(BaseModel):
    ref: str
    kind: str
    title: str
    status: str
    snippet: str


async def search(
    connection: Connection, project: Project, query: str, kinds: list[str] | None = None, limit: int = 20
) -> list[Hit]:
    """Ищет по словам с учётом словоформ; поддерживает "фразу в кавычках", OR и -исключение."""
    if not query.strip():
        raise Invalid("query пустой.")
    kinds = kinds or list(SEARCH_KINDS)
    if unknown := [kind for kind in kinds if kind not in SEARCH_KINDS]:
        raise Invalid(f"Неизвестный вид для поиска: {', '.join(unknown)}. Виды: {', '.join(SEARCH_KINDS)}.")
    union = "\nUNION ALL\n".join(_PARTS[kind] for kind in kinds)
    rows = await connection.fetch(
        f"""
        WITH q AS (SELECT websearch_to_tsquery('russian', $2) AS query, $3::text AS project_key),
        items (kind, ref, title, status, body, search) AS ({union})
        SELECT kind, ref, title, status,
               ts_headline('russian', body, q.query, {_HEADLINE}) AS snippet,
               ts_rank(search, q.query) AS rank
        FROM items, q
        WHERE search @@ q.query
        ORDER BY rank DESC, ref
        LIMIT $4
        """,
        project.id,
        query,
        project.key,
        limit,
    )
    return [
        Hit(ref=row["ref"], kind=row["kind"], title=row["title"], status=row["status"], snippet=row["snippet"])
        for row in rows
    ]
