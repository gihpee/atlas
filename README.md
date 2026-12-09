# Atlas

Сервис, в котором ИИ-агенты ведут задачи, решения, отложенные вопросы и документацию проекта.
Устройство — [docs/DESIGN.md](docs/DESIGN.md), план работ — [docs/PLAN.md](docs/PLAN.md).

## Как начать

1. Зарегистрироваться в вебе Atlas: имя и пароль. Почты нет, забытый пароль не восстанавливается.
2. Завести проект (ключ вроде `LF` стоит в номерах задач, `LF-42`) или открыть ссылку-приглашение от владельца проекта.
3. «Аккаунт» → «Выпустить ключ». Ключ показывается один раз; на каждую машину свой, потерянный отзывается там же.
4. В Claude Code поставить плагин (раздел [«Подключение Claude Code»](#подключение-claude-code)):
   он спросит адрес Atlas и этот ключ.
5. Начать сессию координатора: `/atlas:coordinator LF`.

Ключ пускает только в MCP. В веб входят по имени и паролю, поэтому ключ с машины не даёт управлять аккаунтом и проектами.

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

Запуск сервиса:

```bash
export ATLAS_DATABASE_URL=postgresql://atlas:atlas@127.0.0.1:55432/atlas
```

```bash
cd server && uv run atlas serve
```

Регистрация в вебе задаётся `ATLAS_SIGNUP`: `open` — кто угодно, `invite` — только по ссылке-приглашению в проект,
`off` (по умолчанию) — людей заводит CLI. На своём сервере с `off` человек и вход в веб заводятся так:

```bash
cd server && uv run atlas add-human <имя>
```

```bash
cd server && uv run atlas set-password <имя>
```

`add-human` выдаёт первый ключ для Claude Code; дальше ключи человек выпускает и отзывает сам в разделе «Аккаунт».
`set-password` спрашивает пароль дважды (или читает его из stdin без терминала) и закрывает веб-сессии человека.
После обновления с версии без паролей каждому нужен `set-password`: старый вход ключом в веб больше не работает.

Ключ показывается один раз. Если он потерян, а войти в веб нельзя, новый выпускает сервер
(команда работает на сервере с доступом к базе):

```bash
cd server && uv run atlas reissue-key <имя>
```

По умолчанию прежние ключи остаются действующими. Если ключ мог попасть к чужим, а не просто потерян,
добавь `--revoke-old`: все прежние действующие ключи этого человека перестанут проходить, а команда напишет, сколько отозвано.

```bash
cd server && uv run atlas reissue-key <имя> --revoke-old
```

Проект, его участники, репозитории и области кода. Проект и участников можно завести и в вебе;
репозитории — только CLI (DESIGN.md, раздел 14.7):

```bash
cd server && uv run atlas add-project LF "Looma Float" --owner <имя>
```

```bash
cd server && uv run atlas add-member LF <имя> --role member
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

Тест Playwright: поднимает сервис на отдельной базе с пройденным циклом задачи, открытой регистрацией и Vite.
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
При включении плагин спрашивает адрес Atlas без `/mcp` (например `https://atlas.example.com`) и ключ
из раздела «Аккаунт» в вебе; ключ помечен секретным (`sensitive`) и в файлы проекта не попадает.
Ключ действует во всех проектах человека, проект выбирается при старте сессии.

Проверить плагин из рабочей копии, не устанавливая: `claude --plugin-dir ./plugin`.
Проверка манифестов: `claude plugin validate ./plugin` и `claude plugin validate .`.

Исполнителя координатор запускает отдельной сессией в том же репозитории с первым сообщением
`Ты исполнитель задачи LF-42 в Atlas. Начни с /atlas:executor LF-42.` — бриф сессия берёт из Atlas.

## GitHub

Коммит связывается с задачей трейлером `Atlas-Task: LF-42` в последнем абзаце сообщения.

Репозитории проекта заводит администратор сервера командой `atlas add-repo`: вебхук и ключи GitHub общие на сервис,
и если бы репозиторий мог вписать любой, он получал бы коммиты чужого репозитория.
Связь с GitHub для проектов из веба (GitHub App на репозиторий) — следующий этап, docs/PLAN.md, этап 10.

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

В `deploy/.env` — домен, пароль Postgres, режим регистрации, ключи GitHub и место для копий базы. Затем:

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build
```

Первый человек при `ATLAS_SIGNUP=off`:

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env exec atlas atlas add-human <имя>
```

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env exec atlas atlas set-password <имя>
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
Регистрация и вход ограничены по адресу клиента (крайний правый адрес `X-Forwarded-For`, его ставит caddy),
выпуск ключей, приглашения и новые проекты — по человеку. Пароли, ключи и токены приглашений в журнал не пишутся.
Каждый отказ операции MCP — одна строка WARNING в логгере `atlas.mcp`: `refused op=<операция> human=<имя> role=<роль сессии или -> code=<invalid|not_found|forbidden|session_required|conflict> error=<текст>`.
