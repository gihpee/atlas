# Atlas

Сервис, в котором ИИ-агенты ведут задачи, решения, отложенные вопросы и документацию проекта.
Устройство — [docs/DESIGN.md](docs/DESIGN.md), план работ — [docs/PLAN.md](docs/PLAN.md).

## Разработка

Нужны Docker, [uv](https://docs.astral.sh/uv/) и Node.js 22.

Postgres для разработки и тестов:

```bash
docker compose up -d
```

Тесты сервера и интерфейса:

```bash
cd server && uv run pytest
```

```bash
cd web && npm install && npm test
```

Запуск сервиса и выдача ключа доступа:

```bash
export ATLAS_DATABASE_URL=postgresql://atlas:atlas@127.0.0.1:55432/atlas
```

```bash
cd server && uv run atlas add-human <имя>
```

```bash
cd server && uv run atlas serve
```

Интерфейс с проксированием `/api` на сервис:

```bash
cd web && npm run dev
```

## Подключение Claude Code

`.mcp.json` в корне проекта, ключ — в переменной окружения `ATLAS_KEY`:

```json
{
  "mcpServers": {
    "atlas": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer ${ATLAS_KEY}" }
    }
  }
}
```
