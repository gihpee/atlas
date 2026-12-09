"""Тот, от чьего имени выполняется операция."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from atlas.humans import Human


class Role(StrEnum):
    OWNER = "owner"
    COORDINATOR = "coordinator"
    EXECUTOR = "executor"
    REVIEWER = "reviewer"


AGENT_ROLES = (Role.COORDINATOR, Role.EXECUTOR, Role.REVIEWER)


@dataclass(frozen=True)
class Project:
    id: int
    key: str
    name: str
    context_budget: int


@dataclass(frozen=True)
class Actor:
    """Человек с ролью в проекте.

    У агента есть сессия; у владельца в интерфейсе сессии нет.
    `task_number` — задача исполнителя или проверяющего.
    `is_owner` — человек владелец проекта, а не участник (DESIGN.md, раздел 14.6).
    """

    human: Human
    project: Project
    role: Role
    session_id: int | None = None
    task_number: int | None = None
    is_owner: bool = True
