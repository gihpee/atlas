"""GitHub в памяти: линейная история коммитов по репозиториям."""

from __future__ import annotations

from datetime import datetime, timezone

from atlas.github import CommitData, GitHubError

WEBHOOK_SECRET = "test-webhook-secret"


class FakeGitHub:
    def __init__(self) -> None:
        self.history: dict[str, list[CommitData]] = {}
        self.calls: list[tuple[str, ...]] = []

    def reset(self) -> None:
        self.history.clear()
        self.calls.clear()

    def push(self, full_name: str, sha: str, message: str = "commit") -> str:
        self.history.setdefault(full_name, []).append(
            CommitData(sha, message, "Owner", f"https://github.com/{full_name}/commit/{sha}", datetime.now(timezone.utc))
        )
        return sha

    def _index(self, full_name: str, ref: str) -> int:
        for index, commit in enumerate(self.history.get(full_name, [])):
            if commit.sha.startswith(ref):
                return index
        raise GitHubError(f"GitHub: {full_name}/commits/{ref} не найден.")

    async def commit(self, full_name: str, ref: str) -> CommitData:
        self.calls.append(("commit", full_name, ref))
        return self.history[full_name][self._index(full_name, ref)]

    async def contains(self, full_name: str, head: str, commit: str) -> bool:
        self.calls.append(("contains", full_name, head, commit))
        return self._index(full_name, commit) <= self._index(full_name, head)
