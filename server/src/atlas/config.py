"""Настройки сервиса из переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Настройки сервиса.

    `allowed_hosts` и `allowed_origins` — значения заголовков Host и Origin,
    с которыми принимаются запросы к MCP (защита от DNS rebinding).
    """

    database_url: str
    allowed_hosts: tuple[str, ...] = ("127.0.0.1:*", "localhost:*")
    allowed_origins: tuple[str, ...] = ("http://127.0.0.1:*", "http://localhost:*")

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
        )


def _split(value: str | None) -> tuple[str, ...]:
    return tuple(part.strip() for part in (value or "").split(",") if part.strip())
