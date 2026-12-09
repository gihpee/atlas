"""Настройки сервиса из переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    """Настройки сервиса.

    `allowed_hosts` и `allowed_origins` — значения заголовков Host и Origin,
    с которыми принимаются запросы к MCP (защита от DNS rebinding).
    `github_tokens` — ключи GitHub на чтение по владельцу репозиториев;
    `github_webhook_secret` — секрет подписи вебхуков, общий для всех репозиториев.
    `signup` — регистрация в вебе: open — кто угодно, invite — по приглашению в проект, off — только CLI.
    """

    database_url: str
    allowed_hosts: tuple[str, ...] = ("127.0.0.1:*", "localhost:*")
    allowed_origins: tuple[str, ...] = ("http://127.0.0.1:*", "http://localhost:*")
    github_tokens: dict[str, str] = field(default_factory=dict)
    github_webhook_secret: str | None = None
    github_api: str = "https://api.github.com"
    # Cookie интерфейса только по HTTPS; для localhost браузеры делают исключение.
    cookie_secure: bool = True
    signup: str = "off"

    @classmethod
    def from_env(cls) -> Settings:
        """Читает настройки из `ATLAS_*`."""
        database_url = os.environ.get("ATLAS_DATABASE_URL")
        if not database_url:
            raise RuntimeError("ATLAS_DATABASE_URL is not set")
        defaults = cls(database_url=database_url)
        return cls(
            database_url=database_url,
            allowed_hosts=_split(os.environ.get("ATLAS_ALLOWED_HOSTS")) or defaults.allowed_hosts,
            allowed_origins=_split(os.environ.get("ATLAS_ALLOWED_ORIGINS")) or defaults.allowed_origins,
            github_tokens=_pairs(os.environ.get("ATLAS_GITHUB_TOKENS")),
            github_webhook_secret=os.environ.get("ATLAS_GITHUB_WEBHOOK_SECRET") or None,
            github_api=os.environ.get("ATLAS_GITHUB_API") or defaults.github_api,
            cookie_secure=os.environ.get("ATLAS_COOKIE_SECURE", "1") != "0",
            signup=_signup(os.environ.get("ATLAS_SIGNUP")),
        )


SIGNUP_MODES = ("open", "invite", "off")


def _signup(value: str | None) -> str:
    mode = (value or "off").strip().lower()
    if mode not in SIGNUP_MODES:
        raise RuntimeError("ATLAS_SIGNUP: одно из open, invite, off")
    return mode


def _split(value: str | None) -> tuple[str, ...]:
    return tuple(part.strip() for part in (value or "").split(",") if part.strip())


def _pairs(value: str | None) -> dict[str, str]:
    """`владелец=ключ,владелец=ключ`."""
    pairs = {}
    for part in _split(value):
        owner, sep, token = part.partition("=")
        if not sep or not owner.strip() or not token.strip():
            raise RuntimeError("ATLAS_GITHUB_TOKENS: ожидается владелец=ключ через запятую")
        pairs[owner.strip()] = token.strip()
    return pairs
