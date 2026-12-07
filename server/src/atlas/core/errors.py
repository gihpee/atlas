"""Ошибки операций ядра.

Текст ошибки читает агент, поэтому он называет причину и следующий шаг.
"""

from __future__ import annotations


class AtlasError(Exception):
    code = "error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class Invalid(AtlasError):
    code = "invalid"


class NotFound(AtlasError):
    code = "not_found"


class Forbidden(AtlasError):
    code = "forbidden"


class SessionRequired(AtlasError):
    code = "session_required"


class Conflict(AtlasError):
    """Правка сделана от устаревшей версии."""

    code = "conflict"

    def __init__(self, ref: str, current_version: int) -> None:
        super().__init__(
            f"Версия {ref} устарела: текущая версия {current_version}. "
            f"Перечитать {ref} операцией get и повторить правку от версии {current_version}."
        )
        self.ref = ref
        self.current_version = current_version
