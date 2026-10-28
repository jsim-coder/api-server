from __future__ import annotations

import copy
import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from api_server.address_clone import purge_cloned_titles
from api_server.callbacks import title_alert_notification, title_order_notification
from api_server.fixtures import FixtureStore
from api_server.runtime import (
    SimulatedOrder,
    overlay_title_data,
    remap_envelope,
    title_key,
    with_alert_change,
)

TEST_RUN_ID = "default"
CHANGE_FIELDS = ("mortgages", "interests", "caveats", "unregisteredDealings")
GET_TITLE = "/v3/api/national/titles/{orderId}"
M1_PATTERN = re.compile(r"^M1O([123])(\d{6})R([A-Fa-f0-9]{32})$")
NESTED_PATHS: dict[str, tuple[str, ...]] = {
    "mortgages": ("dealings", "registeredDealings", "mortgages"),
    "interests": ("dealings", "registeredDealings", "interests"),
    "caveats": ("dealings", "registeredDealings", "caveats"),
    "unregisteredDealings": ("unregisteredDealings",),
}
TOP_LEVEL_KEYS: dict[str, tuple[str, ...]] = {
    "mortgages": ("mortgages", "registeredMortgages"),
    "interests": ("interests",),
    "caveats": ("caveats", "registeredCaveats"),
    "unregisteredDealings": ("unregisteredDealings",),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def snapshot_catalogue_titles(store: FixtureStore) -> dict[str, Any]:
    titles: dict[str, Any] = {}
    for fixture in store.list_for_route("GET", GET_TITLE):
        body = fixture.body
        if not isinstance(body, dict):
            continue
        data = body.get("data")
        if not isinstance(data, dict):
            continue
        folio = str(data.get("titleReference") or data.get("folio") or "").strip()
        if not folio:
            continue
        state = str(data.get("state") or fixture.query.get("state") or "").strip().upper()
        titles[title_key(state, folio)] = copy.deepcopy(data)
    return titles


def parse_client_reference(value: str) -> dict[str, str]:
    text = str(value or "").strip()
    match = M1_PATTERN.fullmatch(text)
    if not match:
        return {
            "client_reference": text,
            "workspace": "",
            "client_id": "",
            "session_key": "",
        }
    return {
        "client_reference": text,
        "workspace": match.group(1),
        "client_id": match.group(2),
        "session_key": match.group(3).upper(),
    }


def start_test_session(store: FixtureStore, *, run_id: str = TEST_RUN_ID) -> dict[str, Any]:
    current = dict(store.get_session(run_id) or {})
    reference = store.list_reference_titles(run_id)
    if reference and current.get("started_at") and not current.get("enabled"):
        session = {
            "enabled": True,
            "started_at": str(current.get("started_at") or utc_now()),
            "reset_at": str(current.get("reset_at") or ""),
            "stopped_at": "",
            "title_count": len(reference),
        }
        store.save_session(run_id, session)
        store.save_event(
            run_id,
            {
                "event_id": str(uuid.uuid4()),
                "kind": "session-start",
                "at": utc_now(),
                "title_count": len(reference),
                "resumed": True,
            },
        )
        return session
    if not reference:
        reference = snapshot_catalogue_titles(store)
        store.save_reference_titles(run_id, reference)
    store.clear_runtime(run_id)
    _seed_reference_versions(store, run_id, reference)
    session = {
        "enabled": True,
        "started_at": utc_now(),
        "reset_at": str(current.get("reset_at") or ""),
        "stopped_at": "",
        "title_count": len(reference),
    }
    store.save_session(run_id, session)
    store.save_event(
        run_id,
        {
            "event_id": str(uuid.uuid4()),
            "kind": "session-start",
            "at": session["started_at"],
            "title_count": len(reference),
        },
    )
    return session


def reset_test_session(store: FixtureStore, *, run_id: str = TEST_RUN_ID) -> dict[str, Any]:
    current = dict(store.get_session(run_id) or {})
    purge_cloned_titles(store)
    reference = snapshot_catalogue_titles(store)
    store.save_reference_titles(run_id, reference)
    store.clear_runtime(run_id)
    _seed_reference_versions(store, run_id, reference)
    session = {
        "enabled": bool(current.get("enabled")),
        "started_at": str(current.get("started_at") or ""),
        "reset_at": utc_now(),
        "stopped_at": str(current.get("stopped_at") or ""),
        "title_count": len(reference),
    }
    store.save_session(run_id, session)
    store.save_event(
        run_id,
        {
            "event_id": str(uuid.uuid4()),
            "kind": "session-reset",
            "at": session["reset_at"],
            "title_count": len(reference),
        },
    )
    return session


def stop_test_session(store: FixtureStore, *, run_id: str = TEST_RUN_ID) -> dict[str, Any]:
    current = dict(store.get_session(run_id) or {})
    session = {
        "enabled": False,
        "started_at": str(current.get("started_at") or ""),
        "reset_at": str(current.get("reset_at") or ""),
        "stopped_at": utc_now(),
        "title_count": current.get("title_count") or len(store.list_reference_titles(run_id)),
    }
    store.save_session(run_id, session)
    store.save_event(
        run_id,
        {
            "event_id": str(uuid.uuid4()),
            "kind": "session-stop",
            "at": session["stopped_at"],
            "title_count": session["title_count"],
        },
    )
    return session


def end_test_session(store: FixtureStore, *, run_id: str = TEST_RUN_ID) -> dict[str, Any]:
    store.clear_runtime(run_id)
    store.save_reference_titles(run_id, {})
    session = {
        "enabled": False,
        "started_at": "",
        "reset_at": utc_now(),
        "stopped_at": utc_now(),
        "title_count": 0,
    }
    store.save_session(run_id, session)
    return session


def apply_title_field_change(data: dict[str, Any], field: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if field not in CHANGE_FIELDS:
        raise ValueError("Unsupported change field.")
    payload = copy.deepcopy(data) if isinstance(data, dict) else {}
    stamp = datetime.now().strftime("%d/%m/%Y")
    dealing = {
        "serialNo": "TEST",
        "dealingNo": f"MIT{int(time.time())}",
        "date": stamp,
        "description": f"InfoTrack Test change to {field}",
        "associatedDealings": [],
    }
    cursor: Any = payload
    path = NESTED_PATHS[field]
    for name in path[:-1]:
        nested = cursor.get(name)
        if not isinstance(nested, dict):
            nested = {}
            cursor[name] = nested
        cursor = nested
    leaf = path[-1]
    values = cursor.get(leaf)
    if not isinstance(values, list):
        values = []
    cursor[leaf] = list(values) + [dealing]
    for alias in TOP_LEVEL_KEYS[field]:
        current = payload.get(alias)
        if current is None or isinstance(current, list):
            payload[alias] = list(current or []) + [dealing]
    return payload, dealing


def registered_alerts(store: FixtureStore, *, run_id: str = TEST_RUN_ID) -> list[Any]:
    latest: dict[str, Any] = {}
    for order in store.list_orders(run_id):
        if getattr(order, "kind", "") != "alert":
            continue
        latest[order.title_key] = order
    return list(latest.values())


def trigger_registered_alert(
    engine: Any,
    *,
    title_key_value: str,
    field: str,
    run_id: str = TEST_RUN_ID,
) -> dict[str, Any]:
    store = engine.store
    session = store.get_session(run_id) or {}
    if not session.get("enabled"):
        return {"ok": False, "error": "Start a test session before triggering an alert."}
    if field not in CHANGE_FIELDS:
        return {"ok": False, "error": "Choose mortgages, interests, caveats, or unregistered dealings."}
    alerts = [order for order in registered_alerts(store, run_id=run_id) if order.title_key == title_key_value]
    if not alerts:
        return {"ok": False, "error": "That title does not have a registered alert in this session."}
    alert = alerts[-1]
    version, data = store.active_title_version(run_id, title_key_value)
    if data is None:
        related = [order for order in store.list_orders(run_id) if order.title_key == title_key_value and order.kind == "search"]
        if related and isinstance(related[-1].get_body, dict):
            data = related[-1].get_body.get("data")
    if not isinstance(data, dict):
        data = store.list_reference_titles(run_id).get(title_key_value)
    if not isinstance(data, dict):
        return {"ok": False, "error": "No title data is available to change."}
    mutated, dealing = apply_title_field_change(data, field)
    next_version = int(version or 1) + 1
    store.put_title_version(run_id, title_key_value, next_version, mutated)
    search_order = _immediate_search_order(
        store,
        run_id=run_id,
        title_key_value=title_key_value,
        client_reference=alert.client_reference,
        data=mutated,
        version=next_version,
    )
    store.save_order(search_order)
    alert_body = dict(alert.get_body) if isinstance(alert.get_body, dict) else {}
    alert_data = alert_body.get("data") if isinstance(alert_body.get("data"), dict) else {}
    alert.get_body = {
        **alert_body,
        "data": with_alert_change(
            alert_data,
            description=str(dealing["description"]),
            identifier=str(dealing["dealingNo"]),
        ),
        "status": "Complete",
        "statusMessage": "Complete",
        "displayStatus": "Complete",
    }
    store.save_order(alert)
    payload = _webhook_payload(search_order, field, dealing)
    alert_payload = _titlealert_webhook_payload(alert, dealing)
    store.save_event(
        run_id,
        {
            "event_id": str(uuid.uuid4()),
            "kind": "trigger-alert",
            "at": utc_now(),
            "title_key": title_key_value,
            "field": field,
            "order_id": search_order.order_id,
            "alert_order_id": alert.order_id,
            "client_reference": alert.client_reference,
            "change": dealing,
            "payload": json.dumps(payload),
            "alert_payload": json.dumps(alert_payload),
            "outcome": "queued",
        },
    )
    return {
        "ok": True,
        "error": "",
        "order_id": search_order.order_id,
        "alert_order_id": alert.order_id,
        "change": dealing,
        "payload": payload,
        "alert_payload": alert_payload,
    }


def classify_interaction(method: str, path: str) -> str:
    lowered = path.lower()
    if "titlealert" in lowered:
        return "alert"
    if "/v3/api/files/" in lowered:
        return "file"
    if method.upper() == "POST":
        return "search"
    return "poll"


def should_record_interaction(method: str, path: str, response_body: Any) -> bool:
    path_only = path.split("?", 1)[0]
    if "/health" in path_only or path_only.startswith("/admin"):
        return False
    if "/v3/api/" not in path_only and "/service/au-api/" not in path_only:
        return False
    if method.upper() == "GET" and isinstance(response_body, dict):
        status = str(response_body.get("status") or response_body.get("orderStatus") or "").lower()
        if status in {"waiting", "pending"}:
            return False
    return True


def _seed_reference_versions(store: FixtureStore, run_id: str, reference: dict[str, Any]) -> None:
    for key, data in reference.items():
        store.put_title_version(run_id, key, 1, copy.deepcopy(data))


def _immediate_search_order(
    store: FixtureStore,
    *,
    run_id: str,
    title_key_value: str,
    client_reference: str,
    data: dict[str, Any],
    version: int,
) -> SimulatedOrder:
    related = [
        order
        for order in store.list_orders(run_id)
        if order.title_key == title_key_value and order.kind == "search"
    ]
    source = related[0] if related else None
    order_id = store.allocate_order_id(run_id)
    envelope = remap_envelope(
        overlay_title_data({"status": "Complete", "statusMessage": "Complete", "displayStatus": "Complete"}, data),
        order_id=order_id,
        client_reference=client_reference,
    )
    if source is not None:
        source_body = source.get_body if isinstance(source.get_body, dict) else {}
        if source_body.get("fileUrl") and not envelope.get("fileUrl"):
            envelope["fileUrl"] = source_body["fileUrl"]
    return SimulatedOrder(
        order_id=str(order_id),
        run_id=run_id,
        kind="search",
        path_template="/v3/api/national/titles",
        get_template=GET_TITLE,
        scenario="infotrack-test-change",
        title_key=title_key_value,
        client_reference=client_reference,
        pinned_version=version,
        post_body=remap_envelope({"status": "Pending"}, order_id=order_id, client_reference=client_reference),
        get_body=envelope,
        skip_latency=True,
        source_order_id=str(getattr(source, "source_order_id", "") or ""),
        source_file_id=str(getattr(source, "source_file_id", "") or ""),
    )


def _webhook_payload(order: SimulatedOrder, field: str, dealing: dict[str, Any]) -> dict[str, Any]:
    state, _, folio = order.title_key.partition("#")
    payload = title_order_notification(
        order_id=order.order_id,
        client_reference=order.client_reference,
        state=state,
        folio=folio,
        test_run_id=order.run_id,
    )
    payload["displayStatus"] = "Complete"
    payload["titleOrders"] = [
        {"orderId": int(order.order_id) if str(order.order_id).isdigit() else order.order_id, "status": "Complete"}
    ]
    payload["changeField"] = field
    payload["changeRecord"] = dealing
    return payload


def _titlealert_webhook_payload(order: SimulatedOrder, dealing: dict[str, Any]) -> dict[str, Any]:
    state, _, folio = order.title_key.partition("#")
    body = order.get_body if isinstance(order.get_body, dict) else {}
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    return title_alert_notification(
        order_id=order.order_id,
        client_reference=order.client_reference,
        state=state,
        folio=folio,
        start_date=str(data.get("startDate") or ""),
        end_date=str(data.get("endDate") or ""),
        test_run_id=order.run_id,
        changes=list(data.get("changes") or [])
        or [
            {
                "description": str(dealing.get("description") or "Title change"),
                "statusDate": str(dealing.get("date") or datetime.now().strftime("%d/%m/%Y")),
                "identifier": str(dealing.get("dealingNo") or ""),
            }
        ],
    )


def split_title_key(key: str) -> tuple[str, str]:
    state, _, folio = str(key or "").partition("#")
    return state, folio
