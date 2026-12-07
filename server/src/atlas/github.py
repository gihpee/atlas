"""Чтение из GitHub: коммит по sha и сравнение двух коммитов.

Ключи только на чтение содержимого, по одному на владельца репозиториев:
fine-grained ключ действует в пределах одного аккаунта или одной организации.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import httpx2

from atlas.core.errors import AtlasError


class GitHubError(AtlasError):
    code = "github"


@dataclass(frozen=True)
class CommitData:
    sha: str
    message: str
    author: str | None
    url: str | None
    committed_at: datetime | None


class GitHub(Protocol):
    async def commit(self, full_name: str, ref: str) -> CommitData: ...

    async def contains(self, full_name: str, head: str, commit: str) -> bool:
        """Входит ли `commit` в историю `head`."""
        ...


class GitHubAPI:
    def __init__(
        self, tokens: dict[str, str], base_url: str = "https://api.github.com", transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self.tokens = {owner.lower(): token for owner, token in tokens.items()}
        self.http = httpx2.AsyncClient(
            base_url=base_url,
            transport=transport,
            timeout=20,
            headers={"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"},
        )

    async def aclose(self) -> None:
        await self.http.aclose()

    async def _get(self, full_name: str, path: str) -> dict:
        owner = full_name.split("/", 1)[0].lower()
        headers = {"Authorization": f"Bearer {self.tokens[owner]}"} if owner in self.tokens else {}
        try:
            response = await self.http.get(f"/repos/{full_name}{path}", headers=headers)
        except httpx2.HTTPError as error:
            raise GitHubError(f"GitHub не ответил: {error}. Повторить позже.") from error
        if response.status_code == 404:
            hint = "" if owner in self.tokens else f" Ключа GitHub для владельца {owner} нет: закрытый репозиторий не виден."
            raise GitHubError(f"GitHub: {full_name}{path} не найден.{hint}")
        if response.status_code in (401, 403):
            raise GitHubError(f"GitHub отказал в доступе к {full_name} ({response.status_code}): проверить ключ владельца {owner}.")
        if response.status_code >= 400:
            raise GitHubError(f"GitHub ответил {response.status_code} на {full_name}{path}.")
        return response.json()

    async def commit(self, full_name: str, ref: str) -> CommitData:
        data = await self._get(full_name, f"/commits/{ref}")
        commit = data["commit"]
        date = (commit.get("committer") or commit.get("author") or {}).get("date")
        return CommitData(
            sha=data["sha"],
            message=commit["message"],
            author=(commit.get("author") or {}).get("name"),
            url=data.get("html_url"),
            committed_at=datetime.fromisoformat(date) if date else None,
        )

    async def contains(self, full_name: str, head: str, commit: str) -> bool:
        data = await self._get(full_name, f"/compare/{commit}...{head}?per_page=1")
        return data["status"] in ("ahead", "identical")
