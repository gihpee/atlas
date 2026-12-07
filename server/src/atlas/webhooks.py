"""Вебхук GitHub: push от репозиториев проектов (DESIGN.md, раздел 9).

Подпись `X-Hub-Signature-256` проверяется секретом, общим для вебхука организации
и вебхуков отдельных репозиториев.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from atlas.core import transaction
from atlas.core.git import receive_push

log = logging.getLogger("atlas.webhooks")

router = APIRouter()


def signature(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@router.post("/api/github/webhook", include_in_schema=False)
async def github_webhook(request: Request) -> JSONResponse:
    secret = request.app.state.settings.github_webhook_secret
    if not secret:
        return JSONResponse({"error": "not_configured", "message": "ATLAS_GITHUB_WEBHOOK_SECRET не задан."}, 503)
    body = await request.body()
    given = request.headers.get("x-hub-signature-256", "")
    if not hmac.compare_digest(given, signature(secret, body)):
        return JSONResponse({"error": "bad_signature"}, 401)

    event = request.headers.get("x-github-event", "")
    if event == "ping":
        return JSONResponse({"status": "pong"})
    if event != "push":
        return JSONResponse({"status": "ignored", "event": event}, 202)
    payload = _payload(request.headers.get("content-type", ""), body)
    if payload is None:
        return JSONResponse({"error": "bad_payload"}, 400)
    async with transaction(request.app.state.pool) as connection:
        result = await receive_push(connection, payload, request.headers.get("x-github-delivery"))
    log.info("push %s: %s", payload.get("repository", {}).get("full_name"), result)
    return JSONResponse(result, 200 if result["status"] in ("ok", "duplicate") else 202)


def _payload(content_type: str, body: bytes) -> dict[str, Any] | None:
    try:
        if content_type.startswith("application/x-www-form-urlencoded"):
            return json.loads(parse_qs(body.decode())["payload"][0])
        return json.loads(body)
    except (ValueError, KeyError, IndexError):
        return None
