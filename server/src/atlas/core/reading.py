"""Чтение любой сущности по идентификатору: операция `get`."""

from __future__ import annotations

from atlas.core import render
from atlas.core.actor import Project
from atlas.core.decisions import get_decision
from atlas.core.deferred import get_deferred
from atlas.core.docs import get_doc, get_section, section_history
from atlas.core.findings import get_finding
from atlas.core.git import commit_line, task_commits
from atlas.core.refs import Kind, task
from atlas.core.resolve import existing
from atlas.core.store import Connection
from atlas.core.tasks import get_task


async def read(connection: Connection, project: Project, text: str, history: bool = False) -> str:
    """Сущность или раздел целиком в markdown; `history` — версии раздела."""
    ref = await existing(connection, project, text)
    match ref.kind:
        case Kind.TASK:
            text = render.task_full(await get_task(connection, project, str(ref)))
            if commits := await task_commits(connection, project, str(ref)):
                text += "\n### Коммиты\n" + "\n".join(commit_line(commit) for commit in commits) + "\n"
            return text
        case Kind.DECISION:
            return render.decision(await get_decision(connection, project, str(ref)))
        case Kind.DEFERRED:
            return render.deferred(await get_deferred(connection, project, str(ref)))
        case Kind.FINDING:
            number = await connection.fetchval(
                "SELECT t.number FROM findings f JOIN tasks t ON t.id = f.task_id"
                " WHERE f.project_id = $1 AND f.number = $2",
                project.id,
                ref.number,
            )
            return render.finding(await get_finding(connection, project, str(ref)), task(project.key, number))
        case Kind.DOC:
            return render.doc(await get_doc(connection, project, ref.doc))
    document = await get_doc(connection, project, ref.doc)
    text = render.section(await get_section(connection, project, str(ref)), level=2, title=document.title)
    if history:
        versions = await section_history(connection, project, str(ref))
        lines = [
            f"### v{v.version} · {v.at:%Y-%m-%d %H:%M} · {v.human}" + (f" · основание {v.basis}" if v.basis else "")
            + f"\n{v.body.strip()}\n"
            for v in versions
        ]
        text += "\n## История\n" + "\n".join(lines)
    return text
