from __future__ import annotations

import base64
import json
from typing import Any

from api_server.admin_portal import handle_admin, is_admin_path, request_is_https
from api_server.engine import MockEngine, MockResponse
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
    headers = dict(event.get("headers") or {})
    gateway_cookies = event.get("cookies") or []
    if gateway_cookies:
        existing = next((value for key, value in headers.items() if key.lower() == "cookie"), "")
        combined = "; ".join(part for part in [existing, *gateway_cookies] if part)
        headers["cookie"] = combined
    if is_admin_path(path):
        raw_body = event.get("body")
        payload = b""
        if isinstance(raw_body, str) and raw_body:
            payload = base64.b64decode(raw_body) if event.get("isBase64Encoded") else raw_body.encode()
        result = handle_admin(
            _get_engine(),
            method,
            path,
            query,
            headers,
            payload,
            str(headers.get("content-type") or headers.get("Content-Type") or ""),
            https=request_is_https(headers),
        )
        return _gateway_response(result)
    body: Any = event.get("body")
    if body and event.get("isBase64Encoded"):
        body = None
    elif isinstance(body, str) and body:
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            pass
    result = _get_engine().dispatch(method, path, query=query, headers=headers, body=body)
    return _gateway_response(result)


def _gateway_response(result: MockResponse) -> dict[str, Any]:
    body = result.body if result.raw and isinstance(result.body, str) else json.dumps(result.body)
    response: dict[str, Any] = {"statusCode": result.status, "headers": result.headers, "body": body}
    if result.cookies:
        response["cookies"] = list(result.cookies)
    return response
