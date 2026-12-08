"""Идентификаторы сущностей (DESIGN.md, раздел 3).

| Сущность   | Вид                 | Пример                    |
| задача     | `{ключ}-{n}`        | `LF-42`                   |
| решение    | `{ключ}-D-{n}`      | `LF-D-7`                  |
| отложенное | `{ключ}-B-{n}`      | `LF-B-3`                  |
| находка    | `{ключ}-F-{n}`      | `LF-F-118`                |
| документ   | slug                | `concept/catalog`         |
| раздел     | `{документ}#{slug}` | `concept/catalog#weights` |
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from atlas.core.errors import Invalid

PROJECT_KEY = r"[A-Z][A-Z0-9]{1,9}"
DOC_SLUG = r"[a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)*"
SECTION_SLUG = r"[a-z0-9][a-z0-9-]*"


class Kind(StrEnum):
    TASK = "task"
    DECISION = "decision"
    DEFERRED = "deferred"
    FINDING = "finding"
    DOC = "doc"
    SECTION = "section"


# Буква вида в идентификаторе пронумерованной сущности.
_LETTERS = {Kind.DECISION: "D", Kind.DEFERRED: "B", Kind.FINDING: "F"}
_BY_LETTER = {letter: kind for kind, letter in _LETTERS.items()}

_NUMBERED = re.compile(rf"^({PROJECT_KEY})-(?:([DBF])-)?([1-9][0-9]*)$")
_DOC = re.compile(rf"^({DOC_SLUG})(?:#({SECTION_SLUG}))?$")
_FILE = re.compile(r"\.[A-Za-z0-9]{1,5}$")

FORMATS = (
    "задача LF-42, решение LF-D-7, отложенное LF-B-3, находка LF-F-118, "
    "документ concept/catalog, раздел concept/catalog#weights"
)


@dataclass(frozen=True)
class Ref:
    kind: Kind
    project: str | None = None
    number: int | None = None
    doc: str | None = None
    section: str | None = None

    def __str__(self) -> str:
        if self.kind == Kind.TASK:
            return f"{self.project}-{self.number}"
        if self.kind in _LETTERS:
            return f"{self.project}-{_LETTERS[self.kind]}-{self.number}"
        if self.kind == Kind.SECTION:
            return f"{self.doc}#{self.section}"
        return str(self.doc)

    @property
    def document(self) -> Ref:
        """Документ раздела или сам документ."""
        if self.kind not in (Kind.DOC, Kind.SECTION):
            raise ValueError(f"{self} is not a document reference")
        return Ref(Kind.DOC, doc=self.doc)


def parse(text: str) -> Ref:
    value = text.strip()
    if match := _NUMBERED.match(value):
        project, letter, number = match.groups()
        kind = _BY_LETTER[letter] if letter else Kind.TASK
        return Ref(kind, project=project, number=int(number))
    if match := _DOC.match(value):
        doc, section = match.groups()
        return Ref(Kind.SECTION, doc=doc, section=section) if section else Ref(Kind.DOC, doc=doc)
    hint = " Путь к файлу репозитория — не идентификатор Atlas: его называют в тексте." if _FILE.search(value) else ""
    raise Invalid(f"Не идентификатор: «{text}». Форматы: {FORMATS}.{hint}")


def parse_kind(text: str, *kinds: Kind) -> Ref:
    """Разбирает идентификатор и проверяет, что он одного из видов `kinds`."""
    ref = parse(text)
    if ref.kind not in kinds:
        expected = ", ".join(kind.value for kind in kinds)
        raise Invalid(f"«{text}» — это {ref.kind.value}, а нужен идентификатор вида: {expected}.")
    return ref


def task(project: str, number: int) -> str:
    return f"{project}-{number}"


def numbered(kind: Kind, project: str, number: int) -> str:
    return str(Ref(kind, project=project, number=number))
