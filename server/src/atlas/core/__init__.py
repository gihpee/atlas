"""Ядро: операции над состоянием проекта с проверкой прав и записью событий.

Каждая операция принимает соединение внутри транзакции:
изменение и его событие фиксируются вместе.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg


@asynccontextmanager
async def transaction(pool: asyncpg.Pool) -> AsyncIterator[asyncpg.Connection]:
    async with pool.acquire() as connection, connection.transaction():
        yield connection
