from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from api_server.fixtures import Fixture
from api_server.matching import without_ignored
from api_server.settings import repo_root

POST_GET_TEMPLATES: dict[str, tuple[str, str]] = {
    "/v3/api/national/titles": ("/v3/api/national/titles", "/v3/api/national/titles/{orderId}"),
    "/v3/api/national/titles/address": ("/v3/api/national/titles/address", "/v3/api/national/titles/address/{orderId}"),
    "/v3/api/national/titles/ownername": (
        "/v3/api/national/titles/ownername",
        "/v3/api/national/titles/ownername/{orderId}",
    ),
    "/v3/api/national/titles/lotplan": ("/v3/api/national/titles/lotplan", "/v3/api/national/titles/lotplan/{orderId}"),
    "/v3/api/national/documents": ("/v3/api/national/documents", "/v3/api/national/documents/{orderId}"),
    "/v3/api/national/titles/titlealert": (
        "/v3/api/national/titles/titlealert",
        "/v3/api/national/titles/titlealert/{orderId}",
    ),
}


def captures_dir(root: Path | None = None) -> Path:
    return (root or repo_root()) / "openapi" / "infotrack-data"


def capture_files(directory: Path | None = None) -> list[Path]:
    folder = directory or captures_dir()
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.glob("*.json") if path.is_file())


def fixtures_from_captures(directory: Path | None = None) -> list[Fixture]:
    rows: list[Fixture] = []
    for path in capture_files(directory):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue
        rows.extend(_fixtures_from_capture(payload, path.stem))
    if not rows:
        raise ValueError(f"No capture fixtures found in {directory or captures_dir()}.")
    return rows


def _fixtures_from_capture(payload: dict[str, Any], fallback_id: str) -> list[Fixture]:
    case = payload.get("case") if isinstance(payload.get("case"), dict) else {}
    exchanges = payload.get("exchanges") if isinstance(payload.get("exchanges"), list) else []
    scenario = str(case.get("id") or fallback_id)
    post = _first_post(exchanges)
    if post is None:
        return []
    post_path = str(post.get("path") or case.get("path") or "").split("?", 1)[0]
    templates = POST_GET_TEMPLATES.get(post_path)
    if templates is None:
        return []
    post_template, get_template = templates
    request_body = post.get("request_body") if isinstance(post.get("request_body"), dict) else {}
    post_response = post.get("response_body") if isinstance(post.get("response_body"), dict) else {}
    query = _query_map(post.get("query"), case.get("state"))
    order_id = str(post_response.get("orderId") or "").strip()
    terminal = _terminal_get(exchanges, post_path, order_id)
    if terminal is not None:
        get_body = terminal.get("response_body")
        get_status = _http_status(terminal)
        if not order_id:
            order_id = _order_id_from_path(str(terminal.get("path") or ""), post_path)
    else:
        get_body = post_response
        get_status = _http_status(post)
    request = _request_match(request_body)
    post_status = _http_status(post)
    rows = [
        Fixture(
            method="POST",
            path_template=post_template,
            status=post_status,
            body=post_response if isinstance(post_response, dict) else {"error": "capture"},
            query=query,
            scenario=scenario,
            request=request,
        )
    ]
    if order_id:
        rows.append(
            Fixture(
                method="GET",
                path_template=get_template,
                status=get_status,
                body=get_body,
                query={},
                scenario=scenario,
                path_params={"orderId": order_id},
            )
        )
    return rows


def _first_post(exchanges: list[Any]) -> dict[str, Any] | None:
    for item in exchanges:
        if isinstance(item, dict) and str(item.get("method") or "").upper() == "POST":
            return item
    return None


def _terminal_get(exchanges: list[Any], post_path: str, order_id: str) -> dict[str, Any] | None:
    ranked: list[tuple[int, int, dict[str, Any]]] = []
    prefix = f"{post_path.rstrip('/')}/"
    for index, item in enumerate(exchanges):
        if not isinstance(item, dict) or str(item.get("method") or "").upper() != "GET":
            continue
        path = str(item.get("path") or "").split("?", 1)[0]
        if not path.startswith(prefix):
            continue
        if order_id and not path.endswith(f"/{order_id}"):
            continue
        ranked.append((_get_rank(item), index, item))
    if not ranked:
        return None
    ranked.sort()
    return ranked[-1][2]


def _get_rank(exchange: dict[str, Any]) -> int:
    body = exchange.get("response_body")
    status = str(body.get("status") or "") if isinstance(body, dict) else ""
    if status == "Complete":
        return 3
    if status == "Error":
        return 2
    if _http_status(exchange) >= 500:
        return 1
    return 0


def _http_status(exchange: dict[str, Any]) -> int:
    raw = exchange.get("http_status")
    if raw in (None, ""):
        return 200
    try:
        status = int(raw)
    except (TypeError, ValueError):
        return 200
    if status <= 0:
        return 502
    return status


def _query_map(raw: Any, state: Any) -> dict[str, str]:
    query: dict[str, str] = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            if value is None or isinstance(value, (dict, list)):
                continue
            query[str(key)] = str(value)
    if state and "state" not in query:
        query["state"] = str(state)
    if "state" in query:
        query["state"] = query["state"].strip().upper()
    return query


def _request_match(body: dict[str, Any]) -> dict[str, Any]:
    cleaned = without_ignored(body)
    return cleaned if isinstance(cleaned, dict) else {}


def _order_id_from_path(path: str, post_path: str) -> str:
    prefix = f"{post_path.rstrip('/')}/"
    if path.startswith(prefix):
        return path[len(prefix) :].split("/", 1)[0]
    return path.rsplit("/", 1)[-1]
