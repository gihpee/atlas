"""Сущности в markdown: так их читает агент в `get` и в пакете контекста."""

from __future__ import annotations

from atlas.core.decisions import DecisionView
from atlas.core.deferred import DeferredView
from atlas.core.docs import DocView, SectionView
from atlas.core.tasks import FindingView, TaskCard, TaskView


def _part(heading: str, text: str | None, level: int = 3) -> str:
    if not text or not text.strip():
        return ""
    return f"{'#' * level} {heading}\n{text.strip()}\n"


def _join(*parts: str) -> str:
    return "\n".join(part for part in parts if part)


def card_line(card: TaskCard) -> str:
    areas = f" [{', '.join(card.areas)}]" if card.areas else ""
    round_ = f", круг {card.round}" if card.round > 1 else ""
    line = f"- {card.ref} · {card.status}{round_} · {card.title}{areas}"
    if card.blocked:
        line += " — блок: " + "; ".join(card.blocked)
    return line


def finding_line(finding: FindingView, task_ref: str | None = None) -> str:
    kind = f"{finding.kind}/{finding.severity}" if finding.severity else finding.kind
    where = f"{task_ref}, " if task_ref else ""
    status = "" if finding.status == "open" else f" [{finding.status}: {finding.resolution}]"
    return f"- {finding.ref} ({where}круг {finding.round}, {finding.source}) {kind}: {finding.text}{status}"


def task_brief(view: TaskView, level: int = 2) -> str:
    """Бриф задачи без истории кругов."""
    sub = level + 1
    head = f"{'#' * level} {view.ref} · {view.title}\n"
    meta = f"Статус {view.status}, круг {view.round}, версия {view.version}."
    if view.areas:
        meta += f" Области: {', '.join(view.areas)}."
    if view.blocked:
        meta += "\nБлокировка: " + "; ".join(view.blocked) + "."
    reads = "\n".join(f"- {item.ref}" + (f" — {item.note}" if item.note else "") for item in view.read)
    decisions = "\n".join(f"- {d.ref} «{d.title}» ({d.status})" for d in view.decisions)
    steps = "\n".join(
        f"{step.number}. [{step.status}] {step.title} (v{step.version})"
        + (f" — ждёт {', '.join(step.decisions)}" if step.decisions else "")
        + (f"\n   заметка: {step.note}" if step.note else "")
        for step in view.steps
    )
    current = "Что есть сейчас" + (f" (на {view.current_state_as_of})" if view.current_state_as_of else "")
    return _join(
        head + meta + "\n",
        _part("Цель", view.goal, sub),
        _part("Что прочитать", reads, sub),
        _part("Термины", view.terms, sub),
        _part(current, view.current_state, sub),
        _part("Решения", decisions, sub),
        _part("Черновики", view.drafts, sub),
        _part("Что сделать", view.work, sub),
        _part("Шаги", steps, sub),
        _part("Не входит", view.out_of_scope, sub),
        _part("Проверка до сдачи", view.checks, sub),
        _part("Приёмка", view.acceptance, sub),
        _part("Зависит от", ", ".join(view.depends_on), sub),
        _part("Право править", ", ".join(view.grants), sub),
        _part("Источник", view.source, sub),
    )


def task_rounds(view: TaskView, rounds: set[int] | None = None, level: int = 3) -> str:
    """Отчёты и ревью по кругам."""
    lines = []
    for number in sorted({r.round for r in view.reports} | {r.round for r in view.reviews}):
        if rounds is not None and number not in rounds:
            continue
        lines.append(f"{'#' * level} Круг {number}")
        for report in (r for r in view.reports if r.round == number):
            lines.append(f"Отчёт ({report.created_at:%Y-%m-%d}). Сделано: {report.done}")
            if report.not_done:
                lines.append(f"Не сделано: {report.not_done}")
            lines.append(f"Проверки: {report.checks}")
        for review in (r for r in view.reviews if r.round == number):
            lines.append(f"Ревью {review.kind}: {review.verdict}. {review.summary}")
            if review.fix_plan:
                lines.append(f"План исправлений: {review.fix_plan}")
        lines.append("")
    return "\n".join(lines)


def task_full(view: TaskView) -> str:
    findings = "\n".join(finding_line(f) for f in view.findings)
    return _join(
        task_brief(view),
        task_rounds(view),
        _part("Находки", findings),
        f"Создана {view.created_at:%Y-%m-%d}, изменена {view.updated_at:%Y-%m-%d %H:%M}.\n",
    )


def decision(view: DecisionView, level: int = 2) -> str:
    sub = level + 1
    meta = f"Статус {view.status}, версия {view.version}, предложил {view.proposed_by} {view.created_at:%Y-%m-%d}."
    if view.resolved_by:
        meta += f" Зафиксировал {view.resolved_by} {view.resolved_at:%Y-%m-%d}"
        meta += f" по цитате «{view.quote}»." if view.quote else "."
    options = "\n".join(
        f"- {o.text}" + (f" — отказ: {o.rejected_because}" if o.rejected_because else "") for o in view.options
    )
    links = []
    if view.supersedes:
        links.append(f"заменяет {view.supersedes}")
    if view.superseded_by:
        links.append(f"заменено {view.superseded_by}")
    if view.waiting_tasks:
        links.append(("ждут: " if view.status == "proposed" else "задачи: ") + ", ".join(view.waiting_tasks))
    if view.affects:
        links.append("меняет: " + ", ".join(view.affects))
    return _join(
        f"{'#' * level} {view.ref} · {view.title}\n{meta}\n" + ("; ".join(links) + "\n" if links else ""),
        _part("Вопрос", view.question, sub),
        _part("Варианты", options, sub),
        _part("Выбор", view.choice, sub),
        _part("По умолчанию", view.default_choice, sub),
        _part("Источник", view.source, sub),
    )


def decision_line(view: DecisionView) -> str:
    line = f"- {view.ref} «{view.title}»"
    if view.choice:
        line += f": {view.choice}"
    if view.status == "proposed" and view.default_choice:
        line += f" (по умолчанию: {view.default_choice})"
    if view.quote:
        line += f" — «{view.quote}»"
    if view.waiting_tasks and view.status == "proposed":
        line += f"; ждут: {', '.join(view.waiting_tasks)}"
    return line


def deferred(view: DeferredView, level: int = 2) -> str:
    sub = level + 1
    meta = f"Вид {view.kind}, статус {view.status}, версия {view.version}."
    if view.resolution:
        meta += f" Итог: {view.resolution}."
    return _join(
        f"{'#' * level} {view.ref} · {view.title}\n{meta}\n",
        _part("Решение сейчас", view.now, sub),
        _part("Оговорка", view.concern, sub),
        _part("Почему не сейчас", view.why_not_now, sub),
        _part("Когда вернуться", view.return_when, sub),
        _part("Источник", view.source, sub),
    )


def finding(view: FindingView, task_ref: str) -> str:
    severity = f", {view.severity}" if view.severity else ""
    meta = f"Задача {task_ref}, круг {view.round}, из {view.source}; вид {view.kind}{severity}; статус {view.status}"
    meta += f" ({view.resolution})." if view.resolution else "."
    return f"## {view.ref}\n{meta}\n\n{view.text}\n"


def doc(view: DocView, level: int = 2) -> str:
    meta = f"Вид {view.kind}, версия {view.version}."
    if view.areas:
        meta += f" Области: {', '.join(view.areas)}."
    if view.source:
        meta += f" Источник: {view.source}."
    sections = [section(s, level + 1) for s in view.sections]
    return _join(f"{'#' * level} {view.ref} · {view.title}\n{meta}\n", *sections)


def section(view: SectionView, level: int = 3, title: str | None = None) -> str:
    heading = f"{title} / {view.heading}" if title else view.heading
    meta = f"[{view.ref}, v{view.version}" + (f", основание {view.basis}" if view.basis else "") + "]"
    return f"{'#' * level} {heading} {meta}\n{view.body.strip()}\n"


def stub(ref: str, title: str) -> str:
    return f"- {ref} «{title}» — сокращено, читать get({ref})"
