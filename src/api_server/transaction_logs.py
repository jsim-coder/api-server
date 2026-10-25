from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

MAX_LOG_CHARS = 16000
_SECRET_KEYS = ("authorization", "api_key", "apikey", "password", "secret", "token", "cookie", "signature")

CALL_SEARCH = "search"
CALL_SEARCH_POLL = "search_poll"
CALL_ALERT = "alert"
CALL_ALERT_POLL = "alert_poll"
CALL_FILE = "file"
CALL_WEBHOOK = "webhook"
CALL_OTHER = "other"

CALL_LABELS = {
    CALL_SEARCH: "Title search",
    CALL_SEARCH_POLL: "Title search poll",
    CALL_ALERT: "Title alert",
    CALL_ALERT_POLL: "Title alert poll",
    CALL_FILE: "Title file",
    CALL_WEBHOOK: "Webhook",
    CALL_OTHER: "External call",
}


def classify_event(event: dict[str, Any]) -> tuple[str, str]:
    method = str(event.get("method") or "").upper()
    path = safe_path(str(event.get("path") or event.get("url") or ""))
    lowered = path.lower()
    kind = str(event.get("kind") or "").lower()
    interaction = str(event.get("interaction") or "").lower()
    if (
        kind in {"title", "titlealert", "title-change", "webhook"}
        or interaction == "webhook"
        or "title/order" in lowered
        or "title/alert" in lowered
    ):
        if "alert" in kind or "alert" in lowered:
            return CALL_WEBHOOK, "Title alert webhook"
        return CALL_WEBHOOK, "Title order webhook"
    if interaction == "file" or "/files/" in lowered:
        return CALL_FILE, CALL_LABELS[CALL_FILE]
    if "titlealert" in lowered or interaction == "alert":
        if method == "GET":
            return CALL_ALERT_POLL, CALL_LABELS[CALL_ALERT_POLL]
        return CALL_ALERT, CALL_LABELS[CALL_ALERT]
    if interaction == "poll" or method == "GET":
        return CALL_SEARCH_POLL, CALL_LABELS[CALL_SEARCH_POLL]
    if interaction == "search" or method == "POST":
        return CALL_SEARCH, CALL_LABELS[CALL_SEARCH]
    return CALL_OTHER, CALL_LABELS[CALL_OTHER]


def safe_path(url: str) -> str:
    parts = urlsplit(str(url or ""))
    path = parts.path or str(url or "")
    return path[:240]


def clip_log_value(value: Any, *, limit: int = MAX_LOG_CHARS) -> Any:
    if isinstance(value, dict):
        return {
            str(key): clip_log_value(item, limit=max(limit // max(len(value), 1), 120))
            for key, item in value.items()
            if not _is_secret_key(key)
        }
    if isinstance(value, list):
        cap = min(len(value), 40)
        return [clip_log_value(item, limit=max(limit // max(cap, 1), 120)) for item in value[:cap]]
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    text = value if isinstance(value, str) else _plain(value)
    if len(text) > limit:
        return text[:limit] + "…"
    return value if not isinstance(value, str) else text


def flatten_log_fields(value: Any, prefix: str = "") -> list[dict[str, str]]:
    if value is None or value == "":
        if prefix:
            return [{"field": prefix, "value": ""}]
        return []
    if isinstance(value, dict):
        rows: list[dict[str, str]] = []
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            rows.extend(flatten_log_fields(item, path))
        return rows or ([{"field": prefix, "value": "{}"}] if prefix else [])
    if isinstance(value, list):
        if not value:
            return [{"field": prefix, "value": "[]"}]
        rows = []
        for index, item in enumerate(value):
            path = f"{prefix}[{index}]" if prefix else f"[{index}]"
            rows.extend(flatten_log_fields(item, path))
        return rows
    return [{"field": prefix or "value", "value": _plain(value)}]


def public_headers(headers: dict[str, str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in (headers or {}).items():
        name = str(key)
        if _is_secret_key(name) or name.lower() in {"cookie", "set-cookie"}:
            out[name] = "[redacted]"
        else:
            out[name] = str(value)[:400]
    return out


def public_log_row(event: dict[str, Any]) -> dict[str, Any]:
    kind, label = classify_event(event)
    status = int(event.get("status_code") or event.get("status") or 0)
    request = _as_dict(event.get("request"))
    response = _as_dict(event.get("response"))
    if not status:
        status = int(response.get("status_code") or 0)
    return {
        "event_id": str(event.get("event_id") or ""),
        "created_at": str(event.get("at") or event.get("created_at") or ""),
        "company": "Mitigate",
        "client_id": str(event.get("client_id") or ""),
        "environment": "test",
        "environment_label": "Test",
        "call_kind": kind,
        "label": label,
        "method": str(event.get("method") or request.get("method") or "").upper(),
        "path": safe_path(str(event.get("path") or event.get("url") or request.get("path") or "")),
        "status_code": status,
        "ok": 200 <= status < 400,
        "duration_ms": int(event.get("duration_ms") or 0),
        "client_reference": str(event.get("client_reference") or "")[:50],
        "provider_order_id": str(event.get("order_id") or "")[:40],
        "state": str(event.get("state") or ""),
        "folio_reference": str(event.get("folio") or ""),
        "error": str(event.get("error") or event.get("outcome") or "")[:200],
        "run_id": str(event.get("run_id") or ""),
    }


def public_log_detail(event: dict[str, Any]) -> dict[str, Any]:
    row = public_log_row(event)
    request, response = _request_response(event)
    row["request"] = request
    row["response"] = response
    row["request_rows"] = flatten_log_fields(request)
    row["response_rows"] = flatten_log_fields(response)
    return row


def is_loggable(event: dict[str, Any]) -> bool:
    kind = str(event.get("kind") or "").lower()
    interaction = str(event.get("interaction") or "").lower()
    if kind in {"client", "title", "titlealert", "title-change", "webhook"}:
        return True
    return interaction in {"search", "poll", "alert", "file", "webhook"}


def newest_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    ordered: list[dict[str, Any]] = []
    for event in events:
        event_id = str(event.get("event_id") or "")
        if event_id:
            unique[event_id] = event
        else:
            ordered.append(event)
    merged = ordered + list(unique.values())
    merged.sort(key=lambda item: str(item.get("at") or item.get("created_at") or ""), reverse=True)
    return merged


def matches_filters(row: dict[str, Any], *, client_id: str = "", call_kind: str = "") -> bool:
    if client_id and str(row.get("client_id") or "") != client_id:
        return False
    if call_kind and str(row.get("call_kind") or "") != call_kind:
        return False
    return True


def _request_response(event: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    request = clip_log_value(_as_dict(event.get("request")))
    response = clip_log_value(_as_dict(event.get("response")))
    if request or response:
        return request if isinstance(request, dict) else {}, response if isinstance(response, dict) else {}
    payload = event.get("payload")
    if isinstance(payload, str):
        text = payload
        payload = _maybe_json(payload)
        if not isinstance(payload, dict):
            payload = {"body": text}
    if not isinstance(payload, dict):
        payload = {}
    path = safe_path(str(event.get("path") or event.get("url") or ""))
    request = clip_log_value(
        {
            "method": str(event.get("method") or "POST").upper(),
            "path": path,
            "query": {},
            "path_params": {},
            "body": payload,
        }
    )
    excerpt = event.get("excerpt")
    response = clip_log_value(
        {
            "status_code": int(event.get("status_code") or event.get("status") or 0),
            **({"body": excerpt} if excerpt not in (None, "") else {}),
            **({"outcome": event.get("outcome")} if event.get("outcome") else {}),
        }
    )
    return request if isinstance(request, dict) else {}, response if isinstance(response, dict) else {}


def _maybe_json(value: str) -> Any:
    import json

    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _is_secret_key(key: Any) -> bool:
    name = str(key or "").strip().lower().replace("-", "_")
    return any(token in name for token in _SECRET_KEYS)


def _plain(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
