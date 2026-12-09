import type { Schemas } from "./api/client";
import { STATUS_TEXT } from "./components/common";

type Event = Schemas["EventView"];

const TYPES: Record<string, string> = {
  "task.created": "задача создана",
  "task.brief_edited": "бриф изменён",
  "task.status_changed": "статус",
  "task.round_started": "новый круг",
  "step.updated": "шаг",
  "report.submitted": "отчёт сдан",
  "review.submitted": "ревью",
  "session.started": "сессия начата",
  "decision.proposed": "решение предложено",
  "decision.resolved": "решение зафиксировано",
  "decision.superseded": "решение заменено",
  "doc.created": "документ создан",
  "doc.structure_changed": "состав разделов изменён",
  "section.edited": "раздел изменён",
  "deferred.created": "отложено",
  "deferred.edited": "отложенное изменено",
  "finding.triaged": "находка разобрана",
  "commit.linked": "коммит связан",
  "deploy.recorded": "выкатка",
  "member.joined": "в проекте",
  "member.role_changed": "роль",
  "member.removed": "убран из проекта",
};

const ROLE: Record<string, string> = { owner: "владелец", member: "участник" };

const status = (value: unknown) => STATUS_TEXT[String(value)] ?? String(value);

/** Событие журнала одной строкой. */
export function eventText(event: Event): string {
  const data = event.data as Record<string, unknown>;
  const label = TYPES[event.type] ?? event.type;
  switch (event.type) {
    case "task.status_changed":
      return `${label}: ${status(data.from)} → ${status(data.to)}`;
    case "task.round_started":
      return `${label} ${data.round}`;
    case "step.updated":
      return `${label} ${data.step}${data.status ? `: ${status(data.status)}` : ""}`;
    case "review.submitted":
      return `${label} круга ${data.round}: ${data.verdict === "accept" ? "принять" : "доработать"}`;
    case "decision.resolved":
      return `${label}: ${data.outcome === "accept" ? "принято" : "отклонено"}${data.quote ? ` «${data.quote}»` : ""}`;
    case "session.started":
      return `${label}: ${data.role}`;
    case "finding.triaged":
      return `${label} → ${data.resolution}`;
    case "commit.linked":
      return `${label}: ${data.repo}@${String(data.sha).slice(0, 10)}`;
    case "member.joined":
    case "member.role_changed":
      return `${label}: ${data.name}, ${ROLE[String(data.role)] ?? data.role}`;
    case "member.removed":
      return `${data.name} ${label}`;
    case "deploy.recorded":
      return `${label} ${data.repo}@${String(data.sha).slice(0, 10)} на ${data.env}`;
    default:
      return data.title ? `${label}: ${data.title}` : label;
  }
}

export function author(event: Event): string {
  return event.role ? `${event.human} (${event.role})` : event.human;
}
