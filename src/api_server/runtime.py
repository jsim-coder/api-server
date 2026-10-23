from __future__ import annotations

import copy
import secrets
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any

from api_server.fixtures import Fixture, FixtureStore


GET_TITLE_TEMPLATE = "/v3/api/national/titles/{orderId}"


def new_order_id() -> int:
    return 100_000_000 + secrets.randbelow(900_000_000)


def coerce_order_id(value: int | str | None) -> int | str:
    if value is None or str(value).strip() == "":
        return new_order_id()
    text = str(value).strip()
    return int(text) if text.isdigit() else text


def occurrence_order_id(base: str, occurrence: int) -> str:
    digits = "".join(ch for ch in str(base or "") if ch.isdigit()) or str(base or "").strip()
    if not digits:
        return str(coerce_order_id(None))
    if occurrence <= 1:
        return digits
    return f"{int(occurrence)}{digits}"


def source_order_tokens(order_id: str) -> list[str]:
    token = str(order_id or "").strip()
    if not token:
        return []
    tokens = [token]
    if not token.isdigit():
        return tokens
    for length in range(min(3, len(token) - 1), 0, -1):
        prefix = token[:length]
        rest = token[length:]
        if prefix.isdigit() and int(prefix) >= 2 and rest.isdigit() and rest not in tokens:
            tokens.append(rest)
    return tokens


def title_key(state: str, folio: str) -> str:
    return f"{str(state or '').strip().upper()}#{str(folio or '').strip()}"


@dataclass(frozen=True)
class CatalogueTitle:
    order_id: str
    state: str
    folio: str
    data: dict[str, Any]
    fixture: Fixture


def find_catalogue_title(store: FixtureStore, state: str, folio: str) -> CatalogueTitle | None:
    wanted = title_key(state, folio)
    if wanted == "#":
        return None
    for fixture in store.list_for_route("GET", GET_TITLE_TEMPLATE):
        body = fixture.body if isinstance(fixture.body, dict) else {}
        data = body.get("data") if isinstance(body.get("data"), dict) else None
        if not isinstance(data, dict):
            continue
        found_folio = str(data.get("titleReference") or data.get("folio") or "").strip()
        found_state = str(data.get("state") or fixture.query.get("state") or state or "").strip().upper()
        if title_key(found_state, found_folio) != wanted:
            continue
        order_id = str(fixture.path_params.get("orderId") or body.get("orderId") or "").strip()
        if not order_id:
            continue
        return CatalogueTitle(order_id=order_id, state=found_state, folio=found_folio, data=data, fixture=fixture)
    return None


def find_order_for_reference(store: FixtureStore, run_id: str, kind: str, title_key_value: str, client_reference: str):
    reference = str(client_reference or "").strip()
    if not reference:
        return None
    for order in store.list_orders(run_id):
        if order.kind == kind and order.title_key == title_key_value and str(order.client_reference or "") == reference:
            return order
    return None


def next_occurrence(store: FixtureStore, run_id: str, title_key_value: str) -> int:
    return 1 + sum(1 for order in store.list_orders(run_id) if order.title_key == title_key_value)


def run_id_from(headers: dict[str, str] | None) -> str:
    incoming = {str(key).lower(): str(value) for key, value in (headers or {}).items()}
    return str(incoming.get("x-api-server-run") or "default").strip() or "default"


RUN_TTL_SECONDS = 90 * 24 * 60 * 60


def ttl_epoch(now: float | None = None) -> int:
    return int((now or time.time()) + RUN_TTL_SECONDS)


@dataclass
class SimulatedOrder:
    order_id: str
    run_id: str
    kind: str
    path_template: str
    get_template: str
    scenario: str
    title_key: str
    client_reference: str
    pinned_version: int
    post_body: dict[str, Any]
    get_body: dict[str, Any]
    created_at: float = field(default_factory=time.time)
    skip_latency: bool = False
    source_order_id: str = ""

    def as_item(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_item(cls, item: dict[str, Any]) -> SimulatedOrder:
        return cls(
            order_id=str(item.get("order_id") or ""),
            run_id=str(item.get("run_id") or "default"),
            kind=str(item.get("kind") or "search"),
            path_template=str(item.get("path_template") or ""),
            get_template=str(item.get("get_template") or ""),
            scenario=str(item.get("scenario") or ""),
            title_key=str(item.get("title_key") or ""),
            client_reference=str(item.get("client_reference") or ""),
            pinned_version=int(item.get("pinned_version") or 1),
            post_body=dict(item.get("post_body") or {}),
            get_body=dict(item.get("get_body") or {}),
            created_at=float(item.get("created_at") or time.time()),
            skip_latency=bool(item.get("skip_latency")),
            source_order_id=str(item.get("source_order_id") or ""),
        )


def remap_envelope(body: Any, *, order_id: int | str, client_reference: str) -> dict[str, Any]:
    payload = copy.deepcopy(body) if isinstance(body, dict) else {}
    payload["orderId"] = coerce_order_id(order_id)
    payload["clientReference"] = client_reference
    return payload


def remap_file_url(body: dict[str, Any], order_id: int | str) -> dict[str, Any]:
    payload = dict(body)
    url = payload.get("fileUrl")
    if not isinstance(url, str) or "/files/" not in url:
        return payload
    head, _, tail = url.partition("/files/")
    query = ""
    if "?" in tail:
        tail, _, suffix = tail.partition("?")
        query = f"?{suffix}"
    payload["fileUrl"] = f"{head}/files/{order_id}{query}"
    return payload


def overlay_title_data(body: dict[str, Any], data: Any) -> dict[str, Any]:
    payload = copy.deepcopy(body)
    payload["data"] = copy.deepcopy(data)
    return payload


PERIOD_DAYS = {"ThreeMonth": 90, "SixMonth": 180, "TwelveMonth": 365}


def alert_response_data(title_reference: str, subscription_period: str, start: datetime | None = None) -> dict[str, Any]:
    begun = start or datetime.now()
    days = PERIOD_DAYS.get(str(subscription_period or ""), 90)
    ended = begun + timedelta(days=days)
    payload = {
        "titleReference": title_reference,
        "startDate": begun.strftime("%d/%m/%Y"),
        "endDate": ended.strftime("%d/%m/%Y"),
        "changes": [],
    }
    if subscription_period:
        payload["subscriptionPeriod"] = str(subscription_period)
    return payload


def with_alert_change(data: dict[str, Any], *, description: str, identifier: str) -> dict[str, Any]:
    payload = copy.deepcopy(data)
    changes = list(payload.get("changes") or [])
    changes.append(
        {
            "description": description,
            "statusDate": datetime.now().strftime("%d/%m/%Y"),
            "identifier": identifier,
        }
    )
    payload["changes"] = changes
    return payload


def create_order_from_fixture(
    *,
    run_id: str,
    fixture: Fixture,
    request: dict[str, Any],
    query: dict[str, str],
    get_fixture: Fixture | None,
    active_version: int,
    active_data: Any | None,
    kind: str,
    get_template: str,
    order_id: int | str | None = None,
    source_order_id: str = "",
) -> SimulatedOrder:
    resolved = coerce_order_id(order_id)
    client_reference = str(request.get("clientReference") or request.get("client_reference") or "")
    folio = str(request.get("titleReference") or query.get("titleReference") or "")
    state = str(query.get("state") or "").upper()
    terminal = get_fixture.body if get_fixture and isinstance(get_fixture.body, dict) else {}
    if kind == "search" and active_data is not None:
        snapshot = overlay_title_data(terminal or fixture.body if isinstance(fixture.body, dict) else {}, active_data)
        snapshot = remap_envelope(snapshot, order_id=resolved, client_reference=client_reference)
        snapshot = remap_file_url(snapshot, resolved)
    elif kind == "alert":
        period = str(request.get("subscriptionPeriod") or "")
        snapshot = remap_envelope(terminal or {"status": "Complete"}, order_id=resolved, client_reference=client_reference)
        snapshot["status"] = "Complete"
        snapshot["statusMessage"] = "Complete"
        snapshot["displayStatus"] = "Complete"
        snapshot["data"] = alert_response_data(folio, period)
        snapshot["subscriptionPeriod"] = period
    else:
        snapshot = remap_envelope(copy.deepcopy(terminal), order_id=resolved, client_reference=client_reference)
    pending = remap_envelope(fixture.body, order_id=resolved, client_reference=client_reference)
    if kind == "alert":
        pending["subscriptionPeriod"] = str(request.get("subscriptionPeriod") or "")
    return SimulatedOrder(
        order_id=str(resolved),
        run_id=run_id,
        kind=kind,
        path_template=fixture.path_template,
        get_template=get_template,
        scenario=fixture.scenario,
        title_key=title_key(state, folio),
        client_reference=client_reference,
        pinned_version=active_version,
        post_body=pending,
        get_body=snapshot,
        source_order_id=str(source_order_id or ""),
    )
