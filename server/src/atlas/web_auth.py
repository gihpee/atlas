"""Вход в веб, регистрация и ключи доступа человека (DESIGN.md, раздел 14).

Вход — по имени и паролю; дальше cookie сессии с HttpOnly и SameSite=Strict.
Ключ доступа в веб не пускает: он только для MCP.
"""

from __future__ import annotations

import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import asyncpg
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from atlas.core import transaction
from atlas.core.errors import AtlasError, Forbidden, SessionRequired
from atlas.core.members import accept_invite
from atlas.core.projects import list_projects
from atlas.humans import (
    Human,
    KeyView,
    change_password,
    human_by_password,
    issue_key,
    list_keys,
    register,
    revoke_key,
)

COOKIE = "atlas_session"
SESSION_DAYS = 30

router = APIRouter(prefix="/api")


class TooMany(AtlasError):
    code = "rate_limited"


# Ограничение частоты по адресу клиента и по имени; в памяти процесса.


class _Window:
    def __init__(self, limit: int, seconds: int, message: str) -> None:
        self.limit, self.seconds, self.message = limit, seconds, message
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str, record: bool = True) -> None:
        """Отказывает, если окно заполнено; `record=False` только проверяет."""
        now = time.monotonic()
        if len(self.hits) > 10_000:
            for stale in [k for k, q in self.hits.items() if not q or q[-1] <= now - self.seconds]:
                del self.hits[stale]
        queue = self.hits[key]
        while queue and queue[0] <= now - self.seconds:
            queue.popleft()
        if len(queue) >= self.limit:
            raise TooMany(self.message)
        if record:
            queue.append(now)


_LIMITS = {
    "register": _Window(10, 3600, "Слишком много регистраций с этого адреса: повторить через час."),
    "login": _Window(30, 600, "Слишком много попыток входа с этого адреса: повторить через 10 минут."),
    "login_name": _Window(10, 600, "Слишком много неудачных попыток входа под этим именем: повторить через 10 минут."),
}


def reset_limits() -> None:
    """Для тестов: окна ограничений с нуля."""
    for window in _LIMITS.values():
        window.hits.clear()


def client_address(request: Request) -> str:
    """Адрес клиента: последний в X-Forwarded-For — его дописал ближайший прокси (caddy, шлюз площадки)."""
    forwarded = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    if forwarded:
        return forwarded[-1]
    return request.client.host if request.client else "-"


# Сессии


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def pool_of(request: Request) -> asyncpg.Pool:
    return request.app.state.pool


async def current_human(request: Request) -> Human:
    token = request.cookies.get(COOKIE)
    row = None
    if token:
        row = await pool_of(request).fetchrow(
            "UPDATE web_sessions w SET last_seen_at = now(), expires_at = now() + make_interval(days => $2)"
            " FROM humans h WHERE h.id = w.human_id AND w.token_hash = $1 AND w.expires_at > now()"
            " RETURNING h.id, h.name",
            digest(token),
            SESSION_DAYS,
        )
    if row is None:
        raise SessionRequired("Нужен вход: имя и пароль.")
    return Human(row["id"], row["name"])


Viewer = Annotated[Human, Depends(current_human)]


async def _open_session(request: Request, response: Response, human: Human) -> None:
    token = secrets.token_urlsafe(32)
    await pool_of(request).execute(
        "INSERT INTO web_sessions (human_id, token_hash, expires_at) VALUES ($1, $2, $3)",
        human.id,
        digest(token),
        datetime.now(UTC) + timedelta(days=SESSION_DAYS),
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        samesite="strict",
        secure=request.app.state.settings.cookie_secure,
        path="/api",
    )


class ProjectView(BaseModel):
    key: str
    name: str
    role: Literal["owner", "member"]


class Me(BaseModel):
    human: str
    projects: list[ProjectView]


async def me_of(request: Request, human: Human) -> Me:
    async with pool_of(request).acquire() as connection:
        projects = await list_projects(connection, human)
    return Me(human=human.name, projects=[ProjectView(key=p.key, name=p.name, role=role) for p, role in projects])


# Вход и регистрация


class AuthConfig(BaseModel):
    signup: Literal["open", "invite", "off"] = Field(
        description="open — регистрируется кто угодно, invite — по приглашению, off — регистрации нет."
    )


@router.get("/auth")
async def auth_config(request: Request) -> AuthConfig:
    return AuthConfig(signup=request.app.state.settings.signup)


class RegisterInput(BaseModel):
    name: str = Field(description="2–32 строчные латинские буквы, цифры, «-» и «_».")
    password: str
    invite: str | None = Field(None, description="Токен приглашения: человек сразу становится участником проекта.")


@router.post("/register")
async def register_human(data: RegisterInput, request: Request, response: Response) -> Me:
    mode = request.app.state.settings.signup
    if mode == "off":
        raise Forbidden("Регистрация на этом сервере закрыта: человека заводит администратор.")
    if mode == "invite" and not data.invite:
        raise Forbidden("Регистрация только по приглашению: ссылку даёт владелец проекта.")
    _LIMITS["register"].hit(client_address(request))
    async with transaction(pool_of(request)) as connection:
        human = await register(connection, data.name.strip().lower(), data.password)
        if data.invite:
            await accept_invite(connection, human, data.invite)
    await _open_session(request, response, human)
    return await me_of(request, human)


class LoginInput(BaseModel):
    name: str
    password: str


@router.post("/login")
async def login(data: LoginInput, request: Request, response: Response) -> Me:
    name = data.name.strip()
    _LIMITS["login"].hit(client_address(request))
    _LIMITS["login_name"].hit(name.lower(), record=False)
    human = await human_by_password(pool_of(request), name, data.password)
    if human is None:
        _LIMITS["login_name"].hit(name.lower())
        raise SessionRequired("Имя или пароль не подошли.")
    await _open_session(request, response, human)
    return await me_of(request, human)


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response) -> None:
    if token := request.cookies.get(COOKIE):
        await pool_of(request).execute("DELETE FROM web_sessions WHERE token_hash = $1", digest(token))
    response.delete_cookie(COOKIE, path="/api")


@router.post("/logout-all", status_code=204)
async def logout_all(request: Request, response: Response, human: Viewer) -> None:
    """Закрывает все веб-сессии человека, включая текущую."""
    await pool_of(request).execute("DELETE FROM web_sessions WHERE human_id = $1", human.id)
    response.delete_cookie(COOKIE, path="/api")


class PasswordInput(BaseModel):
    current: str
    new: str


@router.post("/password", status_code=204)
async def password(data: PasswordInput, request: Request, human: Viewer) -> None:
    """Смена пароля; остальные веб-сессии человека закрываются."""
    await change_password(pool_of(request), human, data.current, data.new, digest(request.cookies.get(COOKIE, "")))


@router.get("/me")
async def me(request: Request, human: Viewer) -> Me:
    return await me_of(request, human)


# Ключи доступа для Claude Code


@router.get("/keys")
async def keys(request: Request, human: Viewer) -> list[KeyView]:
    return await list_keys(pool_of(request), human)


class KeyInput(BaseModel):
    name: str = Field(description="Имя ключа, обычно машина: «ноутбук», «сервер сборки».")


class NewKey(BaseModel):
    key: KeyView
    secret: str = Field(description="Сам ключ; показывается один раз.")


@router.post("/keys")
async def new_key(data: KeyInput, request: Request, human: Viewer) -> NewKey:
    view, secret = await issue_key(pool_of(request), human, data.name)
    return NewKey(key=view, secret=secret)


@router.delete("/keys/{key_id}", status_code=204)
async def delete_key(key_id: int, request: Request, human: Viewer) -> None:
    await revoke_key(pool_of(request), human, key_id)
