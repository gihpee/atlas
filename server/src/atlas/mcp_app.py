"""Сервер MCP для агентов: операции из DESIGN.md, раздел 8, поверх слоя ядра.

Каждая операция, кроме `start_session`, принимает `session` — ключ сессии,
по которому сервер находит человека, проект, роль и задачу.
Ошибки ядра уходят агенту текстом с причиной и следующим шагом.
"""

from __future__ import annotations

import functools
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Annotated, Any, Literal

import asyncpg
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from atlas.config import Settings
from atlas.core import context, decisions, deferred, docs, findings, git, reading, sessions, tasks, transaction
from atlas.core.actor import Actor
from atlas.core.errors import AtlasError
from atlas.core.search import SEARCH_KINDS, search as search_items
from atlas.core.store import Connection
from atlas.github import GitHub
from atlas.humans import Human, human_by_key

log = logging.getLogger("atlas.mcp")

INSTRUCTIONS = (
    "Atlas хранит задачи, решения, отложенное, находки и документацию проекта; "
    "операции Atlas — единственный способ читать и менять это состояние. "
    "Работа начинается с start_session: она возвращает ключ сессии и пакет контекста под роль. "
    "Ключ передаётся параметром session во все остальные операции. "
    "Правка существующей сущности идёт от версии base_version; при конфликте версий — перечитать get и повторить. "
    "Идентификаторы: задача LF-42, решение LF-D-7, отложенное LF-B-3, находка LF-F-118, "
    "документ concept/catalog, раздел concept/catalog#weights."
)

Session = Annotated[str, Field(description="Ключ сессии из start_session.")]
TaskRef = Annotated[str, Field(description="Задача, например LF-42.")]
BaseVersion = Annotated[int | None, Field(description="Версия, от которой сделана правка (из get).")]


def build_mcp() -> MCPServer:
    mcp = MCPServer(name="atlas", instructions=INSTRUCTIONS)
    register = mcp.tool(structured_output=False)

    def tool(function):
        """Регистрирует операцию и запоминает её имя для строки отказа в логе."""

        @functools.wraps(function)
        async def operation(*args, **kwargs):
            token = _call.set(_Call(function.__name__))
            try:
                return await function(*args, **kwargs)
            finally:
                _call.reset(token)

        register(operation)
        return operation

    @tool
    async def start_session(
        ctx: Context,
        role: Literal["coordinator", "executor", "reviewer"],
        project: Annotated[str | None, Field(description="Ключ проекта; нужен координатору.")] = None,
        task: Annotated[str | None, Field(description="Задача исполнителя или проверяющего, например LF-42.")] = None,
    ) -> str:
        """Начинает сессию: возвращает ключ сессии и пакет контекста под роль.

        Координатор — role='coordinator', project='LF'. Исполнитель и проверяющий — role и task='LF-42'.
        Исполнитель на задаче ready переводит её в in_progress; проверяющий начинает на задаче submitted или deployed.
        Вызывать в начале работы и заново, если ключ сессии потерян.
        """
        async with _operation(ctx) as (connection, human):
            key, actor = await sessions.start_session(connection, human, role, project, task)
            pack = await context.build(connection, actor, key)
            log.info("session role=%s task=%s pack=%d cut=%s", role, task, pack.size, pack.cut)
            return pack.text

    @tool
    async def get(
        ctx: Context,
        session: Session,
        id: Annotated[str, Field(description="Задача, решение, отложенное, находка, документ или раздел.")],
        history: Annotated[bool, Field(description="Для раздела: показать все версии.")] = False,
    ) -> str:
        """Сущность или раздел целиком в markdown, с текущей версией для правки."""
        async with _session(ctx, session) as (connection, actor):
            return await reading.read(connection, actor.project, id, history)

    @tool
    async def search(
        ctx: Context,
        session: Session,
        query: Annotated[str, Field(description='Слова; "фраза в кавычках", or, -исключение.')],
        kind: Annotated[
            Literal["task", "decision", "deferred", "finding", "doc"] | None,
            Field(description="Искать только в одном виде; doc — документы и разделы."),
        ] = None,
    ) -> str:
        """Текстовый поиск по проекту с учётом словоформ: до 20 совпадений с выдержками."""
        async with _session(ctx, session) as (connection, actor):
            hits = await search_items(connection, actor.project, query, [kind] if kind else None)
        if not hits:
            kinds = kind or ", ".join(SEARCH_KINDS)
            return f"По «{query}» ничего не найдено (искали в: {kinds})."
        return "\n".join(
            f"- {hit.ref} ({hit.kind}, {hit.status}) {hit.title}\n  {hit.snippet.replace(chr(10), ' ')}" for hit in hits
        )

    @tool
    async def save_task(
        ctx: Context,
        session: Session,
        task: tasks.TaskInput,
        id: Annotated[str | None, Field(description="Задача для правки; пусто — новая задача в draft.")] = None,
        base_version: BaseVersion = None,
    ) -> dict[str, Any]:
        """Создаёт задачу или правит бриф и шаги существующей. Только координатор.

        Бриф передаётся целиком. Шаг с number — существующий шаг, без number — новый, отсутствующий — удаляется.
        """
        async with _session(ctx, session) as (connection, actor):
            view = await tasks.save_task(connection, actor, task, id, base_version)
        return {
            "ref": view.ref,
            "status": view.status,
            "version": view.version,
            "steps": [{"number": s.number, "title": s.title, "status": s.status, "version": s.version} for s in view.steps],
            "blocked": view.blocked,
        }

    @tool
    async def move_task(
        ctx: Context, session: Session, id: TaskRef, status: Literal["draft", "ready", "cancelled"]
    ) -> dict[str, Any]:
        """Переводит задачу между draft, ready и cancelled. Только координатор.

        Остальные переходы делают start_session исполнителя, submit_report, submit_review и record_deploy.
        """
        async with _session(ctx, session) as (connection, actor):
            view = await tasks.move_task(connection, actor, id, status)
        return {"ref": view.ref, "status": view.status, "blocked": view.blocked}

    @tool
    async def update_step(
        ctx: Context,
        session: Session,
        task: TaskRef,
        step: Annotated[int, Field(description="Номер шага из брифа.")],
        status: Literal["pending", "in_progress", "done", "skipped"] | None = None,
        note: Annotated[str | None, Field(description="Заметка о ходе работы; заменяет прошлую.")] = None,
        base_version: BaseVersion = None,
    ) -> dict[str, Any]:
        """Отмечает статус шага и заметку. Исполнитель своей задачи или координатор."""
        async with _session(ctx, session) as (connection, actor):
            view = await tasks.update_step(connection, actor, task, step, status, note, base_version)
        return {"task": task, **view.model_dump()}

    @tool
    async def submit_report(
        ctx: Context, session: Session, task: TaskRef, report: tasks.ReportInput
    ) -> dict[str, Any]:
        """Сдаёт отчёт круга: задача → submitted. Только исполнитель своей задачи.

        Находки отчёта: error и discrepancy с severity, question — вопрос владельцу, idea, lesson.
        """
        async with _session(ctx, session) as (connection, actor):
            view = await tasks.submit_report(connection, actor, task, report)
        new = [f.ref for f in view.findings if f.round == view.round and f.source == "report"]
        return {"ref": view.ref, "status": view.status, "round": view.round, "findings": new}

    @tool
    async def submit_review(
        ctx: Context, session: Session, task: TaskRef, review: tasks.ReviewInput
    ) -> dict[str, Any]:
        """Записывает ревью круга: accept — задача accepted, changes — следующий круг in_progress.

        Проверяющий своей задачи или координатор. fixed — находки прошлых кругов, исправление которых подтверждено.
        """
        async with _session(ctx, session) as (connection, actor):
            view = await tasks.submit_review(connection, actor, task, review)
        open_ = [f.ref for f in view.findings if f.status == "open"]
        return {"ref": view.ref, "status": view.status, "round": view.round, "open_findings": open_}

    @tool
    async def propose_decision(ctx: Context, session: Session, decision: decisions.DecisionInput) -> dict[str, Any]:
        """Предлагает решение владельцу. Только координатор.

        waits — задачи, которые блокируются до ответа; affects — документы и разделы, которые решение изменит.
        """
        async with _session(ctx, session) as (connection, actor):
            view = await decisions.propose_decision(connection, actor, decision)
        return {"ref": view.ref, "status": view.status, "waiting_tasks": view.waiting_tasks}

    @tool
    async def resolve_decision(
        ctx: Context,
        session: Session,
        id: Annotated[str, Field(description="Решение, например LF-D-7.")],
        outcome: Literal["accept", "reject"],
        quote: Annotated[str | None, Field(description="Дословная цитата владельца; обязательна координатору.")] = None,
        choice: Annotated[str | None, Field(description="Выбор владельца, если он отличается от предложенного.")] = None,
    ) -> dict[str, Any]:
        """Фиксирует ответ владельца на предложенное решение. Координатор — только с цитатой владельца."""
        async with _session(ctx, session) as (connection, actor):
            view = await decisions.resolve_decision(connection, actor, id, outcome, quote, choice)
        return {"ref": view.ref, "status": view.status, "choice": view.choice, "supersedes": view.supersedes}

    @tool
    async def save_doc(
        ctx: Context,
        session: Session,
        doc: docs.DocInput,
        base_version: BaseVersion = None,
        basis: Annotated[
            str | None, Field(description="Основание: принятое решение для rule и concept; для reference — по желанию.")
        ] = None,
    ) -> dict[str, Any]:
        """Создаёт документ или меняет заголовок, области и состав разделов. Координатор.

        Разделы перечисляются по порядку; отсутствующий раздел убирается. Текст нового раздела — в body,
        текст существующего правится edit_section.
        """
        async with _session(ctx, session) as (connection, actor):
            view = await docs.save_doc(connection, actor, doc, base_version, basis)
        return {
            "ref": view.ref,
            "version": view.version,
            "sections": [{"ref": s.ref, "version": s.version} for s in view.sections],
        }

    @tool
    async def edit_section(
        ctx: Context,
        session: Session,
        section: Annotated[str, Field(description="Раздел, например concept/catalog#weights.")],
        body: Annotated[str, Field(description="Новый текст раздела целиком, markdown.")],
        base_version: Annotated[int, Field(description="Версия раздела, от которой сделана правка.")],
        heading: str | None = None,
        basis: Annotated[
            str | None, Field(description="Принятое решение для rule и concept; исполнителю по праву из брифа не нужно.")
        ] = None,
    ) -> dict[str, Any]:
        """Правит текст раздела. Координатор; исполнитель — разделы concept, на которые бриф даёт право."""
        async with _session(ctx, session) as (connection, actor):
            view = await docs.edit_section(connection, actor, section, body, base_version, heading, basis)
        return {"ref": view.ref, "version": view.version, "basis": view.basis}

    @tool
    async def save_deferred(
        ctx: Context,
        session: Session,
        item: deferred.DeferredInput,
        id: Annotated[str | None, Field(description="Отложенное для правки; пусто — новое.")] = None,
        base_version: BaseVersion = None,
    ) -> dict[str, Any]:
        """Создаёт или правит отложенное. Только координатор."""
        async with _session(ctx, session) as (connection, actor):
            view = await deferred.save_deferred(connection, actor, item, id, base_version)
        return {"ref": view.ref, "status": view.status, "version": view.version}

    @tool
    async def triage(
        ctx: Context,
        session: Session,
        finding: Annotated[str, Field(description="Находка, например LF-F-118.")],
        into: Literal["decision", "deferred", "lesson", "task", "dismiss"],
        payload: Annotated[
            dict[str, Any] | None,
            Field(
                description="Поля новой сущности: как decision у propose_decision, item у save_deferred, "
                "task у save_task; для lesson — slug, title, areas, body."
            ),
        ] = None,
        reason: Annotated[str | None, Field(description="Для dismiss: почему находка отклонена.")] = None,
    ) -> dict[str, Any]:
        """Разбирает открытую находку: превращает в решение, отложенное, урок или задачу либо отклоняет. Координатор."""
        async with _session(ctx, session) as (connection, actor):
            view = await findings.triage(connection, actor, finding, into, payload, reason)
        return {"ref": view.ref, "status": view.status, "resolution": view.resolution}

    @tool
    async def link_commit(
        ctx: Context,
        session: Session,
        task: TaskRef,
        repo: Annotated[str, Field(description="Имя репозитория в проекте, например looma.")],
        sha: Annotated[str, Field(description="sha коммита, можно сокращённый от 7 символов.")],
    ) -> dict[str, Any]:
        """Связывает с задачей коммит без трейлера Atlas-Task. Только координатор."""
        async with _session(ctx, session) as (connection, actor):
            view = await git.link_commit(connection, actor, task, repo, sha, current_github(ctx))
        return {"commit": view.short, "subject": view.subject, "tasks": view.tasks, "envs": view.envs}

    @tool
    async def record_deploy(
        ctx: Context,
        session: Session,
        repo: Annotated[str, Field(description="Имя репозитория в проекте, например looma.")],
        sha: Annotated[str, Field(description="Выкаченный коммит.")],
        env: Annotated[str, Field(description="Окружение, например staging.")],
    ) -> dict[str, Any]:
        """Записывает выкатку коммита на окружение. Только координатор.

        Сданные задачи, все коммиты которых во всех репозиториях вошли в выкатки на env, переходят в deployed.
        """
        async with _session(ctx, session) as (connection, actor):
            result = await git.record_deploy(connection, actor, repo, sha, env, current_github(ctx))
        return result.model_dump()

    return mcp


@dataclass
class _Call:
    """Что известно об операции для строки отказа: имя и роль сессии, когда она разрешена."""

    op: str
    role: str = "-"


_call: ContextVar[_Call | None] = ContextVar("atlas_mcp_call", default=None)
_SECRET = re.compile(r"\b(?:s_|atlas_)[A-Za-z0-9_-]{16,}")


def _log_refusal(human: Human, error: AtlasError) -> None:
    call = _call.get() or _Call("-")
    text = _SECRET.sub("***", " ".join(error.message.splitlines()))
    log.warning("refused op=%s human=%s role=%s code=%s error=%s", call.op, human.name, call.role, error.code, text)


@asynccontextmanager
async def _operation(ctx: Context) -> AsyncIterator[tuple[Connection, Human]]:
    """Транзакция операции; ошибки ядра превращаются в ошибку операции для агента и строку в логе."""
    human = current_human(ctx)
    try:
        async with transaction(current_pool(ctx)) as connection:
            yield connection, human
    except AtlasError as error:
        _log_refusal(human, error)
        raise ToolError(error.message) from error


@asynccontextmanager
async def _session(ctx: Context, key: str) -> AsyncIterator[tuple[Connection, Actor]]:
    async with _operation(ctx) as (connection, human):
        actor = await sessions.resolve_session(connection, human, key)
        if call := _call.get():
            call.role = actor.role.value
        yield connection, actor


def http_endpoint(mcp: MCPServer, settings: Settings) -> ASGIApp:
    """Конечная точка `/mcp`: проверка ключа, затем транспорт Streamable HTTP.

    Вызывается до запуска приложения: создаёт менеджер сессий транспорта,
    который потом запускается в lifespan (`mcp.session_manager.run()`).
    """
    mcp.streamable_http_app(
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=list(settings.allowed_hosts),
            allowed_origins=list(settings.allowed_origins),
        ),
    )
    return KeyGuard(StreamableHTTPASGIApp(mcp.session_manager))


class KeyGuard:
    """Пропускает к MCP только запросы с действующим ключом доступа.

    Найденный человек и пул соединений кладутся в состояние запроса,
    откуда их берут операции через `current_human` и `current_pool`.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        pool = scope["app"].state.pool
        authorization = Headers(scope=scope).get("authorization", "")
        scheme, _, key = authorization.partition(" ")
        human = None
        if scheme.lower() == "bearer" and key.strip():
            human = await human_by_key(pool, key.strip())
        if human is None:
            response = JSONResponse(
                {"error": "unauthorized", "message": "Нужен заголовок Authorization: Bearer <ключ Atlas>."},
                status_code=401,
            )
            await response(scope, receive, send)
            return
        state = scope.setdefault("state", {})
        state["human"] = human
        state["pool"] = pool
        state["github"] = scope["app"].state.github
        await self.app(scope, receive, send)


def _state(ctx: Context):
    request = ctx.request_context.request
    if request is None:
        raise RuntimeError("request reached a tool without passing KeyGuard")
    return request.state


def current_human(ctx: Context) -> Human:
    human = getattr(_state(ctx), "human", None)
    if not isinstance(human, Human):
        raise RuntimeError("request reached a tool without passing KeyGuard")
    return human


def current_pool(ctx: Context) -> asyncpg.Pool:
    return _state(ctx).pool


def current_github(ctx: Context) -> GitHub:
    return _state(ctx).github
