from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from api_server.captures import capture_files, captures_dir as default_captures_dir, fixtures_from_captures
from api_server.fixtures import Fixture, FixtureStore, match_sort_key
from api_server.settings import repo_root

POST_TITLES = "POST /v3/api/national/titles"
GET_TITLE = "GET /v3/api/national/titles/{orderId}"
POST_ALERT = "POST /v3/api/national/titles/titlealert"
CATALOGUE_ROUTES = (
    POST_TITLES,
    GET_TITLE,
    POST_ALERT,
    "GET /v3/api/national/titles/titlealert/{orderId}",
    "POST /v3/api/national/titles/address",
    "GET /v3/api/national/titles/address/{orderId}",
    "POST /v3/api/national/titles/ownername",
    "GET /v3/api/national/titles/ownername/{orderId}",
    "POST /v3/api/national/titles/lotplan",
    "GET /v3/api/national/titles/lotplan/{orderId}",
    "POST /v3/api/national/documents",
    "GET /v3/api/national/documents/{orderId}",
)


def catalogue_path(root: Path | None = None) -> Path:
    return (root or repo_root()) / "fixtures" / "catalogue" / "lto-samples.json"


def load_catalogue_document(path: Path | None = None) -> dict[str, Any]:
    target = path or catalogue_path()
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Catalogue file must be a JSON object.")
    return payload


def _complete_body(row: dict[str, Any]) -> dict[str, Any]:
    search = row.get("search") if isinstance(row.get("search"), dict) else {}
    body = copy.deepcopy(search)
    body["orderId"] = row.get("order_id")
    body["clientReference"] = row.get("client_reference")
    body["status"] = "Complete"
    body["statusMessage"] = "Complete"
    body["displayStatus"] = "Complete"
    body["orderStatus"] = "Complete"
    return body


def fixtures_from_catalogue(payload: dict[str, Any]) -> list[Fixture]:
    titles = payload.get("titles")
    if not isinstance(titles, list) or not titles:
        raise ValueError("Catalogue must include a titles list.")
    rows: list[Fixture] = []
    for item in titles:
        if not isinstance(item, dict):
            continue
        scenario = str(item.get("id") or "sample")
        state = str(item.get("state") or "").strip()
        folio = str(item.get("folio_reference") or "").strip()
        title_type = str(item.get("title_type") or "CertificateOfTitle")
        order_id = str(item.get("order_id") or "").strip()
        if not state or not folio or not order_id:
            continue
        body = _complete_body(item)
        rows.append(
            Fixture(
                method="POST",
                path_template="/v3/api/national/titles",
                status=200,
                body=body,
                query={"state": state},
                scenario=scenario,
                request={"titleReference": folio, "titleType": title_type},
            )
        )
        rows.append(
            Fixture(
                method="GET",
                path_template="/v3/api/national/titles/{orderId}",
                status=200,
                body=body,
                query={},
                scenario=scenario,
                path_params={"orderId": order_id},
            )
        )
        months = int(item.get("alert_period_months") or 0)
        period = {3: "ThreeMonth", 6: "SixMonth", 12: "TwelveMonth"}.get(months)
        if period:
            rows.append(
                Fixture(
                    method="POST",
                    path_template="/v3/api/national/titles/titlealert",
                    status=200,
                    body={
                        "orderId": item.get("order_id"),
                        "clientReference": item.get("client_reference"),
                        "status": "Complete",
                        "statusMessage": "Complete",
                        "displayStatus": "Complete",
                    },
                    query={"state": state},
                    scenario=scenario,
                    request={"titleReference": folio, "subscriptionPeriod": period},
                )
            )
    return rows


def _clear_route(store: FixtureStore, method: str, path_template: str) -> None:
    for row in list(store.list_for_route(method, path_template)):
        store.delete(
            method, path_template, match_sort_key(row.path_params, row.query, row.request, row.scenario)
        )


def load_catalogue_into_store(
    store: FixtureStore,
    path: Path | None = None,
    *,
    captures_dir: Path | None = None,
) -> int:
    """Replace LTO fixtures with staging captures when present. Does not invent unknown titles."""
    if path is not None:
        fixtures = fixtures_from_catalogue(load_catalogue_document(path))
    else:
        folder = captures_dir if captures_dir is not None else default_captures_dir()
        if not capture_files(folder):
            raise ValueError(f"No InfoTrack capture JSON found in {folder}.")
        fixtures = fixtures_from_captures(folder)
    for key in CATALOGUE_ROUTES:
        method, _, template = key.partition(" ")
        _clear_route(store, method, template)
    for fixture in fixtures:
        store.put(fixture)
    return len(fixtures)


def catalogue_route_keys() -> tuple[str, ...]:
    return CATALOGUE_ROUTES
