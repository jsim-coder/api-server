from __future__ import annotations

import json
from typing import Any

from api_server.engine import MockEngine
from api_server.fixtures import build_store
from api_server.settings import load_settings

_engine: MockEngine | None = None


def _get_engine() -> MockEngine:
    global _engine
    if _engine is None:
        settings = load_settings()
        store = build_store(
            kind=settings.store,
            path=settings.store_path,
            table_name=settings.table_name,
            region=settings.aws_region,
        )
        _engine = MockEngine(settings, store)
    return _engine


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    http = (event.get("requestContext") or {}).get("http") or {}
    method = str(http.get("method") or "GET")
    path = str(event.get("rawPath") or "/")
    query = event.get("queryStringParameters") or {}
    headers = event.get("headers") or {}
    body: Any = event.get("body")
    if body and event.get("isBase64Encoded"):
        body = None
    elif isinstance(body, str) and body:
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            pass
    result = _get_engine().dispatch(method, path, query=query, headers=headers, body=body)
    return {
        "statusCode": result.status,
        "headers": result.headers,
        "body": json.dumps(result.body),
    }
