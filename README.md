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

Ключ показывается один раз. Если он потерян, существующему человеку выпускается новый, нового человека заводить не нужно
(команда работает на сервере с доступом к базе):

```bash
cd server && uv run atlas reissue-key <имя>
```

По умолчанию прежние ключи остаются действующими. Если ключ мог попасть к чужим, а не просто потерян,
добавь `--revoke-old`: все прежние действующие ключи этого человека перестанут проходить, а команда напишет, сколько отозвано.

```bash
cd server && uv run atlas reissue-key <имя> --revoke-old
```

```bash
cd server && uv run atlas serve
```

Проект, его репозитории и области кода:

```bash
cd server && uv run atlas add-project LF "Looma Float"
```

```bash
cd server && uv run atlas add-repo LF looma https://github.com/LoomaFloat/looma
```

```bash
cd server && uv run atlas add-area LF orchestrator 'orchestrator/**' --repo looma
```

Интерфейс с проксированием `/api` на сервис:

```bash
cd web && npm run dev
```

Тест Playwright: поднимает сервис на отдельной базе с пройденным циклом задачи и Vite.
`PLAYWRIGHT_CHROMIUM` — путь к уже установленному Chromium, если не хочется скачивать сборку под версию Playwright.

```bash
cd web && npm run e2e
```

После изменения API схема и типы интерфейса обновляются так:

```bash
cd server && uv run atlas openapi > ../web/src/api/openapi.json && cd ../web && npm run gen:api
```

## Подключение Claude Code

Плагин `atlas` из этого репозитория подключает MCP-сервер Atlas и даёт скиллы ролей:
`/atlas:coordinator LF`, `/atlas:executor LF-42`, `/atlas:reviewer LF-42`.

```
/plugin install atlas --marketplace gihpee/atlas
```

На Claude Code старше 2.1.275 — в два шага: `/plugin marketplace add gihpee/atlas`, затем `/plugin install atlas@atlas`.
При включении плагин спрашивает адрес Atlas без `/mcp` (например `https://atlas.example.com`) и ключ доступа
из `atlas add-human`; ключ помечен секретным (`sensitive`) и в файлы проекта не попадает.

Проверить плагин из рабочей копии, не устанавливая: `claude --plugin-dir ./plugin`.
Проверка манифестов: `claude plugin validate ./plugin` и `claude plugin validate .`.

Исполнителя координатор запускает отдельной сессией в том же репозитории с первым сообщением
`Ты исполнитель задачи LF-42 в Atlas. Начни с /atlas:executor LF-42.` — бриф сессия берёт из Atlas.

## GitHub

Коммит связывается с задачей трейлером `Atlas-Task: LF-42` в последнем абзаце сообщения.

Переменные окружения сервиса:

- `ATLAS_GITHUB_WEBHOOK_SECRET` — секрет подписи вебхуков, один на все репозитории;
- `ATLAS_GITHUB_TOKENS` — ключи на чтение содержимого по владельцу репозиториев:
  `LoomaFloat=github_pat_...,gihpee=github_pat_...`.
  Fine-grained ключ действует в пределах одного аккаунта или организации, поэтому ключей по одному на владельца.

Вебхук: адрес `https://<сервис>/api/github/webhook`, тип `application/json`, событие push, секрет из `ATLAS_GITHUB_WEBHOOK_SECRET`.
Для организации — один вебхук в настройках организации, для личного аккаунта — вебхук в каждом репозитории.

## Размещение

На сервере нужны Docker с Compose и DNS-запись домена на этот сервер; порты 80 и 443 открыты.
Caddy сам получает сертификат TLS, отдаёт интерфейс и передаёт сервису `/api` и `/mcp`.

```bash
cp deploy/.env.example deploy/.env
```

В `deploy/.env` — домен, пароль Postgres, ключи GitHub и место для копий базы. Затем:

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build
```

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env exec atlas atlas add-human <имя>
```

Копия базы делается каждый день в `BACKUP_AT` (UTC) в том `backups` и, если задан `BACKUP_REMOTE`, через rclone в S3 или на другой сервер.
Копия сейчас и проверка восстановления из последней копии во временную базу:

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env exec backup backup.sh
```

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env exec backup restore-check.sh
```

Доступность проверяется внешним мониторингом по `https://<домен>/api/health`; журналы — `docker compose logs`, по 5 файлов до 20 МБ на контейнер.
Каждый отказ операции MCP — одна строка WARNING в логгере `atlas.mcp`: `refused op=<операция> human=<имя> role=<роль сессии или -> code=<invalid|not_found|forbidden|session_required|conflict> error=<текст>`.
