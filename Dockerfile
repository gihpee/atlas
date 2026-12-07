# Образы размещения: atlas (сервис), web (caddy с собранным интерфейсом), backup (копии базы).
# Сборка из корня репозитория: docker compose -f deploy/compose.yaml build

FROM node:22-alpine AS web-build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim AS atlas
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv PATH=/app/.venv/bin:$PATH
WORKDIR /app
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY server/ ./
RUN uv sync --locked --no-dev
RUN useradd --system --uid 1000 atlas
USER atlas
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
CMD ["atlas", "serve", "--host", "0.0.0.0", "--port", "8000"]

FROM caddy:2-alpine AS web
COPY --from=web-build /web/dist /srv
COPY deploy/Caddyfile /etc/caddy/Caddyfile

FROM postgres:16-alpine AS backup
RUN apk add --no-cache rclone
COPY deploy/backup.sh deploy/restore-check.sh /usr/local/bin/
CMD ["backup.sh", "--daily"]
