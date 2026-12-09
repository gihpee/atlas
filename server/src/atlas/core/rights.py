"""Права по таблице из DESIGN.md, раздел 5.

Чтение разрешено всем, поэтому здесь только действия, которые меняют состояние.
"""

from __future__ import annotations

from enum import StrEnum

from atlas.core.actor import Actor, Role
from atlas.core.errors import Forbidden


class Action(StrEnum):
    TASK_EDIT = "бриф и перевод задачи по доске"
    STEP_UPDATE = "отметка шагов и заметки"
    REPORT_SUBMIT = "сдача отчёта"
    REVIEW_SUBMIT = "ревью"
    DECISION_PROPOSE = "предложение решения"
    DECISION_RESOLVE = "фиксация решения"
    RULE_EDIT = "правка документов rule"
    CONCEPT_EDIT = "правка документов concept"
    REFERENCE_EDIT = "правка документов reference и lesson"
    DEFERRED_EDIT = "правка отложенного"
    FINDING_TRIAGE = "разбор находок"
    GIT_EDIT = "связь коммитов и запись выкатки"


class Scope(StrEnum):
    ANY = "any"
    OWN_TASK = "own_task"
    GRANT = "grant"


_MANAGERS = {Role.COORDINATOR: Scope.ANY, Role.OWNER: Scope.ANY}

RULES: dict[Action, dict[Role, Scope]] = {
    Action.TASK_EDIT: _MANAGERS,
    Action.STEP_UPDATE: {**_MANAGERS, Role.EXECUTOR: Scope.OWN_TASK},
    Action.REPORT_SUBMIT: {Role.EXECUTOR: Scope.OWN_TASK},
    Action.REVIEW_SUBMIT: {**_MANAGERS, Role.REVIEWER: Scope.OWN_TASK},
    Action.DECISION_PROPOSE: _MANAGERS,
    Action.DECISION_RESOLVE: _MANAGERS,
    Action.RULE_EDIT: _MANAGERS,
    Action.CONCEPT_EDIT: {**_MANAGERS, Role.EXECUTOR: Scope.GRANT},
    Action.REFERENCE_EDIT: _MANAGERS,
    Action.DEFERRED_EDIT: _MANAGERS,
    Action.FINDING_TRIAGE: _MANAGERS,
    Action.GIT_EDIT: _MANAGERS,
}

# Что делать агенту, которому отказано.
_HINTS = {
    Action.DECISION_PROPOSE: "Вопрос владельцу оформляется находкой вида question в отчёте или ревью.",
    Action.RULE_EDIT: "Изменение правил предлагается находкой вида question.",
    Action.CONCEPT_EDIT: "Изменение концепции предлагается находкой; правку разрешает право в брифе задачи.",
}


def scope(actor: Actor, action: Action) -> Scope | None:
    return RULES[action].get(actor.role)


def require(actor: Actor, action: Action, task_number: int | None = None, granted: bool = False) -> None:
    """Проверяет право `actor` на `action`.

    `task_number` — задача, к которой относится действие;
    `granted` — бриф задачи исполнителя даёт право на изменяемый документ или раздел.
    """
    if action == Action.DECISION_RESOLVE and not actor.is_owner:
        raise Forbidden(
            "Решения фиксирует только владелец проекта: в вебе или в своей сессии координатора. "
            "Участник предлагает решение операцией propose_decision."
        )
    allowed = RULES[action].get(actor.role)
    if allowed == Scope.ANY:
        return
    if allowed == Scope.OWN_TASK and task_number is not None and task_number == actor.task_number:
        return
    if allowed == Scope.GRANT and granted:
        return
    roles = ", ".join(role.value for role in RULES[action])
    reason = {
        Scope.OWN_TASK: "только в своей задаче",
        Scope.GRANT: "только по праву из брифа своей задачи",
    }.get(allowed, "")
    message = f"Роль {actor.role.value} не может выполнить действие «{action.value}»"
    message += f" {reason}." if reason else f". Его выполняет: {roles}."
    if hint := _HINTS.get(action):
        message += f" {hint}"
    raise Forbidden(message)
