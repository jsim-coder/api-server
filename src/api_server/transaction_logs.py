from __future__ import annotations

from datetime import datetime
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


def _as_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or isinstance(value, bool):
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _http_status(value: Any) -> int:
    number = _as_int(value, 0)
    return number if 100 <= number <= 599 else 0


def extract_title_ref(event: dict[str, Any]) -> tuple[str, str]:
    request = _as_dict(event.get("request"))
    response = _as_dict(event.get("response"))
    req_body = _as_dict(request.get("body"))
    query = _as_dict(request.get("query"))
    res_body = response.get("body")
    res_body = res_body if isinstance(res_body, dict) else {}
    nested = res_body.get("data") if isinstance(res_body.get("data"), dict) else {}
    folio = str(
        event.get("folio")
        or event.get("folio_reference")
        or req_body.get("titleReference")
        or req_body.get("folio_reference")
        or req_body.get("folio")
        or res_body.get("titleReference")
        or nested.get("titleReference")
        or nested.get("folio")
        or ""
    ).strip()
    state = str(
        event.get("state")
        or query.get("state")
        or req_body.get("state")
        or res_body.get("state")
        or nested.get("state")
        or ""
    ).strip().upper()
    return state, folio


def public_log_row(event: dict[str, Any]) -> dict[str, Any]:
    kind, label = classify_event(event)
    request = _as_dict(event.get("request"))
    response = _as_dict(event.get("response"))
    status = (
        _http_status(event.get("status_code"))
        or _http_status(event.get("status"))
        or _http_status(response.get("status_code"))
    )
    state, folio = extract_title_ref(event)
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
        "duration_ms": max(0, _as_int(event.get("duration_ms"), 0)),
        "client_reference": str(event.get("client_reference") or "")[:50],
        "provider_order_id": str(event.get("order_id") or "")[:40],
        "state": state,
        "folio_reference": folio,
        "error": str(event.get("error") or event.get("outcome") or "")[:200],
        "run_id": str(event.get("run_id") or ""),
    }


def enrich_log_rows(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    by_order: dict[str, tuple[str, str]] = {}
    by_reference: dict[str, tuple[str, str]] = {}
    for event in events:
        try:
            row = public_log_row(event)
        except (TypeError, ValueError):
            continue
        order_id = str(row.get("provider_order_id") or "")
        reference = str(row.get("client_reference") or "")
        state = str(row.get("state") or "")
        folio = str(row.get("folio_reference") or "")
        if folio:
            if order_id:
                by_order[order_id] = (state, folio)
            if reference:
                by_reference[reference] = (state, folio)
        rows.append(row)
    for row in rows:
        if str(row.get("folio_reference") or ""):
            continue
        found = by_order.get(str(row.get("provider_order_id") or "")) or by_reference.get(
            str(row.get("client_reference") or "")
        )
        if not found:
            continue
        state, folio = found
        if state and not row.get("state"):
            row["state"] = state
        row["folio_reference"] = folio
    return rows


def public_log_detail(event: dict[str, Any]) -> dict[str, Any]:
    row = public_log_row(event)
    request, response = _request_response(event)
    interaction = str(event.get("interaction") or row.get("call_kind") or "").strip()
    if interaction and "interaction" not in request:
        request = {"interaction": interaction, **request}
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


def folio_label(row: dict[str, Any]) -> str:
    return " ".join(part for part in (str(row.get("state") or ""), str(row.get("folio_reference") or "")) if part).strip()


def logs_newest_first(value: str) -> bool:
    return str(value or "").strip().lower() not in {"oldest", "asc", "oldest_first"}


def format_log_when(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    return parsed.strftime("%d/%m/%Y %H:%M:%S")


def matches_filters(row: dict[str, Any], *, client_id: str = "", call_kind: str = "", folio: str = "") -> bool:
    if client_id and str(row.get("client_id") or "") != client_id:
        return False
    if call_kind and str(row.get("call_kind") or "") != call_kind:
        return False
    wanted_folio = str(folio or "").strip()
    if wanted_folio and wanted_folio.lower() != "all":
        needle = wanted_folio.lower()
        label = folio_label(row).lower()
        token = str(row.get("folio_reference") or "").strip().lower()
        if needle not in {label, token} and not label.endswith(f" {needle}"):
            return False
    return True


def _request_response(event: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    request = _as_dict(event.get("request"))
    response = _as_dict(event.get("response"))
    payload = event.get("payload")
    payload_text = payload if isinstance(payload, str) else ""
    if isinstance(payload, str):
        parsed = _maybe_json(payload)
        payload = parsed if isinstance(parsed, dict) else {"body": payload_text}
    if not isinstance(payload, dict):
        payload = {}
    path = safe_path(str(event.get("path") or event.get("url") or request.get("path") or ""))
    if not request:
        request = {
            "method": str(event.get("method") or "POST").upper(),
            "path": path,
            "query": {},
            "path_params": {},
            "body": payload,
        }
    excerpt = event.get("excerpt")
    status = int(event.get("status_code") or event.get("status") or response.get("status_code") or 0)
    if not response:
        response = {}
    if status and not response.get("status_code"):
        response = {**response, "status_code": status}
    if excerpt not in (None, "") and not response.get("body"):
        response = {**response, "body": excerpt}
    if event.get("outcome") and not response.get("outcome"):
        response = {**response, "outcome": event.get("outcome")}
    clipped_request = clip_log_value(request)
    clipped_response = clip_log_value(response)
    return (
        clipped_request if isinstance(clipped_request, dict) else {},
        clipped_response if isinstance(clipped_response, dict) else {},
    )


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
