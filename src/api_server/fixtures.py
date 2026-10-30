from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key


@dataclass(frozen=True)
class Fixture:
    method: str
    path_template: str
    status: int
    body: Any
    query: dict[str, str]
    scenario: str
    path_params: dict[str, str] = field(default_factory=dict)
    request: dict[str, Any] = field(default_factory=dict)


def match_token(value: Any) -> str | None:
    if value is None or isinstance(value, (dict, list)):
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else format(value, "g")
    return str(value)


def scalar_fields(body: Any) -> dict[str, str]:
    if not isinstance(body, dict):
        return {}
    fields: dict[str, str] = {}
    for key, value in body.items():
        token = match_token(value)
        if token is not None:
            fields[str(key)] = token
    return fields


def _tokens(values: dict[str, Any] | None) -> dict[str, str]:
    tokens: dict[str, str] = {}
    for key, value in (values or {}).items():
        token = match_token(value)
        if token is not None:
            tokens[str(key)] = token
    return tokens


def match_sort_key(
    path_params: dict[str, Any] | None,
    query: dict[str, Any] | None,
    request: dict[str, Any] | None,
    scenario: str = "",
) -> str:
    from api_server.matching import canonical_request

    path_tokens = _tokens(path_params)
    query_tokens = _tokens(query)
    request_canon = json.loads(canonical_request(request or {}))
    if not path_tokens and not query_tokens and request_canon == {} and not scenario:
        return "DEFAULT"
    payload: dict[str, Any] = {"path": path_tokens, "query": query_tokens, "request": request_canon}
    if scenario:
        payload["scenario"] = scenario
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _satisfies(expected: dict[str, Any] | None, actual: dict[str, Any] | None) -> bool:
    expected_tokens = _tokens(expected)
    actual_tokens = _tokens(actual)
    return all(actual_tokens.get(key) == token for key, token in expected_tokens.items())


def constraint_count(fixture: Fixture) -> int:
    from api_server.matching import nested_constraint_count

    return len(_tokens(fixture.path_params)) + len(_tokens(fixture.query)) + nested_constraint_count(fixture.request)


def select_fixture(
    rows: list[Fixture],
    path_params: dict[str, Any] | None,
    query: dict[str, Any] | None,
    request: dict[str, Any] | None,
) -> Fixture | None:
    from api_server.matching import select_fixture as nested_select

    return nested_select(rows, path_params, query, request)


def route_key(method: str, path_template: str) -> str:
    return f"{method.upper()} {path_template}"


class FixtureStore:
    def get(
        self,
        method: str,
        path_template: str,
        query: dict[str, str] | None = None,
        *,
        path_params: dict[str, str] | None = None,
        request: dict[str, Any] | None = None,
    ) -> Fixture | None:
        raise NotImplementedError

    def put(self, fixture: Fixture) -> None:
        raise NotImplementedError

    def delete(self, method: str, path_template: str, sort_key: str) -> None:
        raise NotImplementedError

    def list_for_route(self, method: str, path_template: str) -> list[Fixture]:
        raise NotImplementedError

    def list_interests(self) -> list[str]:
        return []

    def save_interests(self, interests: list[str]) -> None:
        raise NotImplementedError

    def get_webhook(self) -> tuple[str, str]:
        registered = self.get_registered_webhooks()
        return registered["title"], registered["title_payload"]

    def save_webhook(self, url: str, payload: str) -> None:
        raise NotImplementedError

    def get_registered_webhooks(self) -> dict[str, str]:
        return {"title": "", "titlealert": "", "title_payload": "", "titlealert_payload": ""}

    def save_registered_webhooks(
        self,
        *,
        title_url: str | None = None,
        titlealert_url: str | None = None,
        title_payload: str | None = None,
        titlealert_payload: str | None = None,
    ) -> None:
        raise NotImplementedError

    def get_title_timing(self, run_id: str = "default") -> tuple[int, int]:
        return 0, 0

    def save_title_timing(self, delay_seconds: int, min_gets: int, run_id: str = "default") -> None:
        raise NotImplementedError

    def touch_title_order(self, order_id: str, *, now: float, increment_get: bool) -> tuple[float, int]:
        return now, 1 if increment_get else 0

    def allocate_order_id(self, run_id: str) -> str:
        from api_server.runtime import new_order_id

        return str(new_order_id())

    def save_order(self, order: Any) -> None:
        return None

    def get_order(self, run_id: str, order_id: str) -> Any:
        return None

    def list_orders(self, run_id: str) -> list[Any]:
        return []

    def active_title_version(self, run_id: str, title_key: str) -> tuple[int, Any | None]:
        return 1, None

    def put_title_version(self, run_id: str, title_key: str, version: int, data: Any) -> None:
        return None

    def save_event(self, run_id: str, event: dict[str, Any]) -> None:
        return None

    def list_events(self, run_id: str) -> list[dict[str, Any]]:
        return []

    def list_all_events(self) -> list[dict[str, Any]]:
        return self.list_events("default")

    def get_event(self, run_id: str, event_id: str) -> dict[str, Any] | None:
        wanted = str(event_id or "")
        found = None
        for item in self.list_events(run_id):
            if str(item.get("event_id") or "") == wanted:
                found = item
        return dict(found) if found else None

    def get_session(self, run_id: str) -> dict[str, Any]:
        return {}

    def save_session(self, run_id: str, session: dict[str, Any]) -> None:
        return None

    def list_reference_titles(self, run_id: str) -> dict[str, Any]:
        return {}

    def save_reference_titles(self, run_id: str, titles: dict[str, Any]) -> None:
        return None

    def clear_runtime(self, run_id: str) -> None:
        return None

    def put_provider_file(
        self, file_id: str, content: bytes, *, filename: str = "", aliases: tuple[str, ...] = ()
    ) -> None:
        return None

    def get_provider_file(self, file_id: str) -> tuple[str, bytes] | None:
        return None


class MemoryStore(FixtureStore):
    def __init__(self) -> None:
        self._rows: dict[str, list[Fixture]] = {}
        self._interests: list[str] = []
        self._webhook_url = ""
        self._webhook_payload = ""
        self._titlealert_webhook_url = ""
        self._titlealert_webhook_payload = ""
        self._delay_seconds = 0
        self._min_gets = 0
        self._run_timing: dict[str, tuple[int, int]] = {}
        self._title_clocks: dict[str, dict[str, float | int]] = {}
        self._orders: dict[str, Any] = {}
        self._title_versions: dict[str, dict[int, Any]] = {}
        self._active_versions: dict[str, int] = {}
        self._events: list[dict[str, Any]] = []
        self._provider_files: dict[str, tuple[str, bytes]] = {}
        self._provider_aliases: dict[str, str] = {}
        self._sessions: dict[str, dict[str, Any]] = {}
        self._reference: dict[str, dict[str, Any]] = {}
        self._order_counters: dict[str, int] = {}
        self._lock = threading.RLock()

    def _persist(self) -> None:
        return None

    def allocate_order_id(self, run_id: str) -> str:
        from api_server.runtime import allocated_order_id, reserved_catalogue_order_ids

        key = str(run_id or "default").strip() or "default"
        reserved = reserved_catalogue_order_ids(self)
        with self._lock:
            current = int(self._order_counters.get(key) or 0)
            while True:
                current += 1
                token = allocated_order_id(current)
                if token not in reserved:
                    self._order_counters[key] = current
                    self._persist()
                    return token

    def list_interests(self) -> list[str]:
        return list(self._interests)

    def save_interests(self, interests: list[str]) -> None:
        self._interests = sorted(set(interests))

    def get_webhook(self) -> tuple[str, str]:
        registered = self.get_registered_webhooks()
        return registered["title"], registered["title_payload"]

    def save_webhook(self, url: str, payload: str) -> None:
        self.save_registered_webhooks(title_url=url, title_payload=payload)

    def get_registered_webhooks(self) -> dict[str, str]:
        return {
            "title": self._webhook_url,
            "titlealert": self._titlealert_webhook_url,
            "title_payload": self._webhook_payload,
            "titlealert_payload": self._titlealert_webhook_payload,
        }

    def save_registered_webhooks(
        self,
        *,
        title_url: str | None = None,
        titlealert_url: str | None = None,
        title_payload: str | None = None,
        titlealert_payload: str | None = None,
    ) -> None:
        if title_url is not None:
            self._webhook_url = title_url
        if titlealert_url is not None:
            self._titlealert_webhook_url = titlealert_url
        if title_payload is not None:
            self._webhook_payload = title_payload
        if titlealert_payload is not None:
            self._titlealert_webhook_payload = titlealert_payload

    def get_title_timing(self, run_id: str = "default") -> tuple[int, int]:
        overlay = self._run_timing.get(str(run_id or "").strip())
        if overlay is not None:
            return overlay
        return self._delay_seconds, self._min_gets

    def save_title_timing(self, delay_seconds: int, min_gets: int, run_id: str = "default") -> None:
        delay = max(0, int(delay_seconds))
        gets = max(0, int(min_gets))
        key = str(run_id or "").strip()
        if key and key != "default":
            self._run_timing[key] = (delay, gets)
            return
        self._delay_seconds = delay
        self._min_gets = gets

    def touch_title_order(self, order_id: str, *, now: float, increment_get: bool) -> tuple[float, int]:
        from api_server.runtime import ttl_epoch

        key = str(order_id).strip()
        clock = self._title_clocks.get(key)
        expires = clock.get("expires_at") if clock else None
        expired = expires not in (None, "", 0) and float(expires) <= now
        if clock is None or expired:
            clock = {"started_at": now, "get_count": 0, "expires_at": ttl_epoch(now)}
        if increment_get:
            clock["get_count"] = int(clock.get("get_count") or 0) + 1
        clock["expires_at"] = ttl_epoch(now)
        self._title_clocks[key] = clock
        return float(clock["started_at"]), int(clock["get_count"])

    def save_order(self, order: Any) -> None:
        with self._lock:
            self._orders[f"{order.run_id}:{order.order_id}"] = order

    def get_order(self, run_id: str, order_id: str) -> Any:
        return self._orders.get(f"{run_id}:{order_id}")

    def list_orders(self, run_id: str) -> list[Any]:
        prefix = f"{run_id}:"
        return [order for key, order in self._orders.items() if key.startswith(prefix)]

    def active_title_version(self, run_id: str, title_key: str) -> tuple[int, Any | None]:
        key = f"{run_id}:{title_key}"
        version = self._active_versions.get(key, 1)
        data = (self._title_versions.get(key) or {}).get(version)
        return version, data

    def put_title_version(self, run_id: str, title_key: str, version: int, data: Any) -> None:
        key = f"{run_id}:{title_key}"
        versions = dict(self._title_versions.get(key) or {})
        versions[int(version)] = data
        self._title_versions[key] = versions
        self._active_versions[key] = int(version)

    def save_event(self, run_id: str, event: dict[str, Any]) -> None:
        item = dict(event)
        item["run_id"] = run_id
        event_id = str(item.get("event_id") or "")
        if event_id:
            for index, existing in enumerate(self._events):
                if existing.get("run_id") == run_id and str(existing.get("event_id") or "") == event_id:
                    self._events[index] = item
                    break
            else:
                self._events.append(item)
        else:
            self._events.append(item)
        if len(self._events) > 500:
            self._events = self._events[-400:]

    def list_events(self, run_id: str) -> list[dict[str, Any]]:
        return [item for item in self._events if item.get("run_id") == run_id]

    def list_all_events(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._events]

    def get_event(self, run_id: str, event_id: str) -> dict[str, Any] | None:
        wanted = str(event_id or "")
        fallback = None
        for item in self._events:
            if str(item.get("event_id") or "") != wanted:
                continue
            if item.get("run_id") == run_id:
                return dict(item)
            fallback = item
        return dict(fallback) if fallback else None

    def get_session(self, run_id: str) -> dict[str, Any]:
        return dict(self._sessions.get(run_id) or {})

    def save_session(self, run_id: str, session: dict[str, Any]) -> None:
        self._sessions[run_id] = dict(session)

    def list_reference_titles(self, run_id: str) -> dict[str, Any]:
        return dict(self._reference.get(run_id) or {})

    def save_reference_titles(self, run_id: str, titles: dict[str, Any]) -> None:
        self._reference[run_id] = dict(titles)

    def clear_runtime(self, run_id: str) -> None:
        prefix = f"{run_id}:"
        self._orders = {key: value for key, value in self._orders.items() if not key.startswith(prefix)}
        self._title_versions = {key: value for key, value in self._title_versions.items() if not key.startswith(prefix)}
        self._active_versions = {key: value for key, value in self._active_versions.items() if not key.startswith(prefix)}
        self._events = [item for item in self._events if item.get("run_id") != run_id]
        self._title_clocks = {key: value for key, value in self._title_clocks.items() if not key.startswith(prefix)}
        self._order_counters.pop(run_id, None)
        self._run_timing.pop(run_id, None)

    def put_provider_file(
        self, file_id: str, content: bytes, *, filename: str = "", aliases: tuple[str, ...] = ()
    ) -> None:
        token = str(file_id or "").strip()
        body = bytes(content or b"")
        if not token or not body:
            return
        name = str(filename or f"{token}.pdf").strip() or f"{token}.pdf"
        self._provider_files[token] = (name, body)
        for alias in aliases:
            key = str(alias or "").strip()
            if key and key != token:
                self._provider_aliases[key] = token

    def get_provider_file(self, file_id: str) -> tuple[str, bytes] | None:
        token = str(file_id or "").strip()
        if not token:
            return None
        found = self._provider_files.get(token)
        if found is None:
            target = self._provider_aliases.get(token)
            found = self._provider_files.get(target) if target else None
        if found is None:
            return None
        return found[0], bytes(found[1])

    def list_for_route(self, method: str, path_template: str) -> list[Fixture]:
        return list(self._rows.get(route_key(method, path_template), []))

    def get(
        self,
        method: str,
        path_template: str,
        query: dict[str, str] | None = None,
        *,
        path_params: dict[str, str] | None = None,
        request: dict[str, Any] | None = None,
    ) -> Fixture | None:
        rows = self.list_for_route(method, path_template)
        if not rows:
            return None
        return select_fixture(rows, path_params or {}, query or {}, request or {})

    def put(self, fixture: Fixture) -> None:
        key = route_key(fixture.method, fixture.path_template)
        incoming = match_sort_key(fixture.path_params, fixture.query, fixture.request, fixture.scenario)
        rows = [
            row
            for row in self._rows.get(key, [])
            if match_sort_key(row.path_params, row.query, row.request, row.scenario) != incoming
        ]
        rows.append(fixture)
        self._rows[key] = rows

    def delete(self, method: str, path_template: str, sort_key: str) -> None:
        key = route_key(method, path_template)
        self._rows[key] = [
            row
            for row in self._rows.get(key, [])
            if match_sort_key(row.path_params, row.query, row.request, row.scenario) != sort_key
        ]


class FileStore(MemoryStore):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        self._load()

    def _persist(self) -> None:
        self._write()

    def _load(self) -> None:
        if not self.path.is_file():
            return
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return
        portal = payload.get("__portal__")
        if isinstance(portal, dict):
            saved = portal.get("interests") or []
            if isinstance(saved, list):
                self._interests = sorted(str(item) for item in saved)
            hook = portal.get("webhook")
            if isinstance(hook, dict):
                self._webhook_url = str(hook.get("title_url") or hook.get("url") or "")
                self._webhook_payload = str(hook.get("title_payload") or hook.get("payload") or "")
                self._titlealert_webhook_url = str(hook.get("titlealert_url") or "")
                self._titlealert_webhook_payload = str(hook.get("titlealert_payload") or "")
            timing = portal.get("title_timing")
            if isinstance(timing, dict):
                self._delay_seconds = _as_int(timing.get("delay_seconds"), 0)
                self._min_gets = _as_int(timing.get("min_gets"), 0)
            run_timing = portal.get("run_timing")
            if isinstance(run_timing, dict):
                loaded_timing: dict[str, tuple[int, int]] = {}
                for key, row in run_timing.items():
                    if isinstance(row, dict):
                        loaded_timing[str(key)] = (
                            _as_int(row.get("delay_seconds"), 0),
                            _as_int(row.get("min_gets"), 0),
                        )
                self._run_timing = loaded_timing
            clocks = portal.get("title_clocks")
            if isinstance(clocks, dict):
                loaded: dict[str, dict[str, float | int]] = {}
                for order_id, clock in clocks.items():
                    if not isinstance(clock, dict):
                        continue
                    loaded[str(order_id)] = {
                        "started_at": float(clock.get("started_at") or 0),
                        "get_count": _as_int(clock.get("get_count"), 0),
                    }
                self._title_clocks = loaded
            runtime = portal.get("runtime")
            if isinstance(runtime, dict):
                from api_server.runtime import SimulatedOrder

                for item in runtime.get("orders") or []:
                    if isinstance(item, dict):
                        order = SimulatedOrder.from_item(item)
                        self._orders[f"{order.run_id}:{order.order_id}"] = order
                for key, versions in (runtime.get("titles") or {}).items():
                    if isinstance(versions, dict):
                        self._title_versions[str(key)] = {int(version): data for version, data in versions.items()}
                for key, version in (runtime.get("active") or {}).items():
                    self._active_versions[str(key)] = int(version)
                events = runtime.get("events")
                if isinstance(events, list):
                    self._events = [item for item in events if isinstance(item, dict)]
                sessions = runtime.get("sessions")
                if isinstance(sessions, dict):
                    self._sessions = {
                        str(run_id): dict(payload)
                        for run_id, payload in sessions.items()
                        if isinstance(payload, dict)
                    }
                reference = runtime.get("reference")
                if isinstance(reference, dict):
                    loaded_ref: dict[str, dict[str, Any]] = {}
                    for run_id, titles in reference.items():
                        if isinstance(titles, dict):
                            loaded_ref[str(run_id)] = dict(titles)
                    self._reference = loaded_ref
                counters = runtime.get("order_counters")
                if isinstance(counters, dict):
                    loaded_counters: dict[str, int] = {}
                    for run_id, value in counters.items():
                        try:
                            loaded_counters[str(run_id)] = int(value)
                        except (TypeError, ValueError):
                            continue
                    self._order_counters = loaded_counters
        for key, rows in payload.items():
            if key.startswith("__") or not isinstance(rows, list):
                continue
            method, _, template = key.partition(" ")
            for row in rows or []:
                super().put(
                    Fixture(
                        method=method,
                        path_template=template,
                        status=int(row.get("status", 200)),
                        body=row.get("body"),
                        query=_tokens(row.get("query") or {}),
                        scenario=str(row.get("scenario") or "default"),
                        path_params=_tokens(row.get("path_params") or {}),
                        request=row.get("request") if isinstance(row.get("request"), dict) else {},
                    )
                )

    def put(self, fixture: Fixture) -> None:
        super().put(fixture)
        self._write()

    def delete(self, method: str, path_template: str, sort_key: str) -> None:
        super().delete(method, path_template, sort_key)
        self._write()

    def save_interests(self, interests: list[str]) -> None:
        super().save_interests(interests)
        self._write()

    def save_webhook(self, url: str, payload: str) -> None:
        super().save_webhook(url, payload)
        self._write()

    def save_registered_webhooks(
        self,
        *,
        title_url: str | None = None,
        titlealert_url: str | None = None,
        title_payload: str | None = None,
        titlealert_payload: str | None = None,
    ) -> None:
        super().save_registered_webhooks(
            title_url=title_url,
            titlealert_url=titlealert_url,
            title_payload=title_payload,
            titlealert_payload=titlealert_payload,
        )
        self._write()

    def save_title_timing(self, delay_seconds: int, min_gets: int, run_id: str = "default") -> None:
        super().save_title_timing(delay_seconds, min_gets, run_id=run_id)
        self._write()

    def touch_title_order(self, order_id: str, *, now: float, increment_get: bool) -> tuple[float, int]:
        result = super().touch_title_order(order_id, now=now, increment_get=increment_get)
        self._write()
        return result

    def save_order(self, order: Any) -> None:
        super().save_order(order)
        self._write()

    def put_title_version(self, run_id: str, title_key: str, version: int, data: Any) -> None:
        super().put_title_version(run_id, title_key, version, data)
        self._write()

    def save_event(self, run_id: str, event: dict[str, Any]) -> None:
        super().save_event(run_id, event)
        self._write()

    def save_session(self, run_id: str, session: dict[str, Any]) -> None:
        super().save_session(run_id, session)
        self._write()

    def save_reference_titles(self, run_id: str, titles: dict[str, Any]) -> None:
        super().save_reference_titles(run_id, titles)
        self._write()

    def clear_runtime(self, run_id: str) -> None:
        super().clear_runtime(run_id)
        self._write()

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        dumped: dict[str, Any] = {}
        for key, rows in self._rows.items():
            dumped[key] = [
                {
                    "scenario": row.scenario,
                    "status": row.status,
                    "path_params": row.path_params,
                    "query": row.query,
                    "request": row.request,
                    "body": row.body,
                }
                for row in rows
            ]
        dumped["__portal__"] = {
            "interests": self._interests,
            "webhook": {
                "url": self._webhook_url,
                "payload": self._webhook_payload,
                "title_url": self._webhook_url,
                "title_payload": self._webhook_payload,
                "titlealert_url": self._titlealert_webhook_url,
                "titlealert_payload": self._titlealert_webhook_payload,
            },
            "title_timing": {"delay_seconds": self._delay_seconds, "min_gets": self._min_gets},
            "run_timing": {
                key: {"delay_seconds": delay, "min_gets": gets}
                for key, (delay, gets) in self._run_timing.items()
            },
            "title_clocks": self._title_clocks,
            "runtime": {
                "orders": [order.as_item() for order in self._orders.values()],
                "titles": self._title_versions,
                "active": self._active_versions,
                "events": self._events,
                "sessions": self._sessions,
                "reference": self._reference,
                "order_counters": self._order_counters,
            },
        }
        self.path.write_text(json.dumps(dumped, indent=2), encoding="utf-8")


class DynamoDbStore(FixtureStore):
    def __init__(self, table_name: str, region: str) -> None:
        self.table = boto3.resource("dynamodb", region_name=region).Table(table_name)

    def list_for_route(self, method: str, path_template: str) -> list[Fixture]:
        items: list[dict[str, Any]] = []
        query_kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("pk").eq(route_key(method, path_template)),
            "ConsistentRead": True,
        }
        while True:
            response = self.table.query(**query_kwargs)
            items.extend(response.get("Items") or [])
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            query_kwargs["ExclusiveStartKey"] = last_key
        fixtures: list[Fixture] = []
        for item in items:
            query = json.loads(item.get("query_json") or "{}")
            body = json.loads(item.get("body_json") or "null")
            path_params = json.loads(item.get("path_params_json") or "{}")
            request = json.loads(item.get("request_json") or "{}")
            fixtures.append(
                Fixture(
                    method=method,
                    path_template=path_template,
                    status=int(item.get("status", 200)),
                    body=body,
                    query=_tokens(query),
                    scenario=str(item.get("scenario") or "default"),
                    path_params=_tokens(path_params),
                    request=request if isinstance(request, dict) else {},
                )
            )
        return fixtures

    def get(
        self,
        method: str,
        path_template: str,
        query: dict[str, str] | None = None,
        *,
        path_params: dict[str, str] | None = None,
        request: dict[str, Any] | None = None,
    ) -> Fixture | None:
        rows = self.list_for_route(method, path_template)
        if not rows:
            return None
        return select_fixture(rows, path_params or {}, query or {}, request or {})

    def put(self, fixture: Fixture) -> None:
        self.table.put_item(
            Item={
                "pk": route_key(fixture.method, fixture.path_template),
                "sk": match_sort_key(fixture.path_params, fixture.query, fixture.request, fixture.scenario),
                "status": fixture.status,
                "body_json": json.dumps(fixture.body),
                "path_params_json": json.dumps(_tokens(fixture.path_params)),
                "query_json": json.dumps(_tokens(fixture.query)),
                "request_json": json.dumps(fixture.request),
                "scenario": fixture.scenario,
            }
        )

    def delete(self, method: str, path_template: str, sort_key: str) -> None:
        self.table.delete_item(Key={"pk": route_key(method, path_template), "sk": sort_key})

    def list_interests(self) -> list[str]:
        item = self.table.get_item(Key={"pk": "ADMIN#portal", "sk": "interests"}).get("Item") or {}
        saved = json.loads(item.get("interests_json") or "[]")
        if not isinstance(saved, list):
            return []
        return sorted(str(entry) for entry in saved)

    def save_interests(self, interests: list[str]) -> None:
        self.table.put_item(
            Item={
                "pk": "ADMIN#portal",
                "sk": "interests",
                "interests_json": json.dumps(sorted(set(interests))),
            }
        )

    def get_webhook(self) -> tuple[str, str]:
        registered = self.get_registered_webhooks()
        return registered["title"], registered["title_payload"]

    def save_webhook(self, url: str, payload: str) -> None:
        self.save_registered_webhooks(title_url=url, title_payload=payload)

    def get_registered_webhooks(self) -> dict[str, str]:
        item = self.table.get_item(Key={"pk": "ADMIN#portal", "sk": "webhook"}).get("Item") or {}
        title = str(item.get("title_url") or item.get("url") or "")
        return {
            "title": title,
            "titlealert": str(item.get("titlealert_url") or ""),
            "title_payload": str(item.get("title_payload") or item.get("payload") or ""),
            "titlealert_payload": str(item.get("titlealert_payload") or ""),
        }

    def save_registered_webhooks(
        self,
        *,
        title_url: str | None = None,
        titlealert_url: str | None = None,
        title_payload: str | None = None,
        titlealert_payload: str | None = None,
    ) -> None:
        current = self.get_registered_webhooks()
        title = current["title"] if title_url is None else title_url
        alert = current["titlealert"] if titlealert_url is None else titlealert_url
        title_body = current["title_payload"] if title_payload is None else title_payload
        alert_body = current["titlealert_payload"] if titlealert_payload is None else titlealert_payload
        self.table.put_item(
            Item={
                "pk": "ADMIN#portal",
                "sk": "webhook",
                "url": title,
                "payload": title_body,
                "title_url": title,
                "title_payload": title_body,
                "titlealert_url": alert,
                "titlealert_payload": alert_body,
            }
        )

    def get_title_timing(self, run_id: str = "default") -> tuple[int, int]:
        key = str(run_id or "").strip()
        if key and key != "default":
            item = self.table.get_item(Key={"pk": f"RUN#{key}", "sk": "TITLE_TIMING"}).get("Item") or {}
            if item:
                return _as_int(item.get("delay_seconds"), 0), _as_int(item.get("min_gets"), 0)
        item = self.table.get_item(Key={"pk": "ADMIN#portal", "sk": "title_timing"}).get("Item") or {}
        return _as_int(item.get("delay_seconds"), 0), _as_int(item.get("min_gets"), 0)

    def save_title_timing(self, delay_seconds: int, min_gets: int, run_id: str = "default") -> None:
        delay = max(0, int(delay_seconds))
        gets = max(0, int(min_gets))
        key = str(run_id or "").strip() or "default"
        if key != "default":
            from api_server.runtime import ttl_epoch

            self.table.put_item(
                Item={
                    "pk": f"RUN#{key}",
                    "sk": "TITLE_TIMING",
                    "delay_seconds": delay,
                    "min_gets": gets,
                    "expires_at": ttl_epoch(),
                }
            )
            return
        self.table.put_item(
            Item={
                "pk": "ADMIN#portal",
                "sk": "title_timing",
                "delay_seconds": delay,
                "min_gets": gets,
            }
        )

    def touch_title_order(self, order_id: str, *, now: float, increment_get: bool) -> tuple[float, int]:
        from decimal import Decimal

        from api_server.runtime import ttl_epoch

        key = str(order_id).strip()
        values: dict[str, Any] = {":now": Decimal(str(now)), ":ttl": Decimal(str(ttl_epoch(now)))}
        expression = "SET started_at = if_not_exists(started_at, :now), expires_at = :ttl"
        if increment_get:
            expression += " ADD get_count :one"
            values[":one"] = Decimal("1")
        item = self.table.update_item(
            Key={"pk": "TITLE#clock", "sk": key},
            UpdateExpression=expression,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        ).get("Attributes") or {}
        return float(item.get("started_at") or now), _as_int(item.get("get_count"), 0)

    def allocate_order_id(self, run_id: str) -> str:
        from decimal import Decimal

        from api_server.runtime import allocated_order_id, reserved_catalogue_order_ids, ttl_epoch

        key = str(run_id or "default").strip() or "default"
        reserved = reserved_catalogue_order_ids(self)
        token = ""
        for _ in range(64):
            item = (
                self.table.update_item(
                    Key={"pk": f"RUN#{key}", "sk": "COUNTER#ORDER"},
                    UpdateExpression="ADD #last :one SET expires_at = :ttl",
                    ExpressionAttributeNames={"#last": "last"},
                    ExpressionAttributeValues={":one": Decimal("1"), ":ttl": Decimal(str(ttl_epoch()))},
                    ReturnValues="ALL_NEW",
                ).get("Attributes")
                or {}
            )
            token = allocated_order_id(_as_int(item.get("last"), 0))
            if token not in reserved:
                return token
        return token

    def save_order(self, order: Any) -> None:
        from api_server.runtime import ttl_epoch

        self.table.put_item(
            Item={
                "pk": f"RUN#{order.run_id}",
                "sk": f"ORDER#{order.order_id}",
                "body_json": json.dumps(order.as_item()),
                "expires_at": ttl_epoch(),
            }
        )

    def get_order(self, run_id: str, order_id: str) -> Any:
        from api_server.runtime import SimulatedOrder

        item = self.table.get_item(Key={"pk": f"RUN#{run_id}", "sk": f"ORDER#{order_id}"}).get("Item") or {}
        raw = item.get("body_json")
        if not raw:
            return None
        payload = json.loads(raw)
        return SimulatedOrder.from_item(payload) if isinstance(payload, dict) else None

    def list_orders(self, run_id: str) -> list[Any]:
        from api_server.runtime import SimulatedOrder

        items: list[dict[str, Any]] = []
        query_kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("pk").eq(f"RUN#{run_id}") & Key("sk").begins_with("ORDER#"),
            "ConsistentRead": True,
        }
        while True:
            response = self.table.query(**query_kwargs)
            items.extend(response.get("Items") or [])
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            query_kwargs["ExclusiveStartKey"] = last_key
        orders: list[Any] = []
        for item in items:
            raw = item.get("body_json")
            if not raw:
                continue
            payload = json.loads(raw)
            if isinstance(payload, dict):
                orders.append(SimulatedOrder.from_item(payload))
        return orders

    def put_title_version(self, run_id: str, title_key: str, version: int, data: Any) -> None:
        from api_server.runtime import ttl_epoch

        ttl = ttl_epoch()
        self.table.put_item(
            Item={
                "pk": f"RUN#{run_id}",
                "sk": f"TITLE#{title_key}#V#{version}",
                "body_json": json.dumps(data),
                "expires_at": ttl,
            }
        )
        self.table.put_item(
            Item={
                "pk": f"RUN#{run_id}",
                "sk": f"TITLE#{title_key}#ACTIVE",
                "version": int(version),
                "body_json": json.dumps(data),
                "expires_at": ttl,
            }
        )

    def active_title_version(self, run_id: str, title_key: str) -> tuple[int, Any | None]:
        item = self.table.get_item(
            Key={"pk": f"RUN#{run_id}", "sk": f"TITLE#{title_key}#ACTIVE"},
            ConsistentRead=True,
        ).get("Item") or {}
        if not item:
            return 1, None
        data = json.loads(item.get("body_json") or "null")
        return _as_int(item.get("version"), 1) or 1, data

    def save_event(self, run_id: str, event: dict[str, Any]) -> None:
        from api_server.runtime import ttl_epoch

        event_id = str(event.get("event_id") or event.get("id") or uuid.uuid4())
        payload = dict(event)
        payload["event_id"] = event_id
        payload["run_id"] = run_id
        dumped = json.dumps(payload, default=str)
        if len(dumped) > 350_000:
            from api_server.transaction_logs import clip_log_value

            payload["request"] = clip_log_value(payload.get("request"), limit=2000)
            payload["response"] = clip_log_value(payload.get("response"), limit=2000)
            dumped = json.dumps(payload, default=str)
        created = str(payload.get("at") or payload.get("created_at") or "")
        expires = ttl_epoch()
        self.table.put_item(
            Item={
                "pk": f"RUN#{run_id}",
                "sk": f"EVENT#{event_id}",
                "body_json": dumped,
                "expires_at": expires,
            }
        )
        self.table.put_item(
            Item={
                "pk": "EVENTS",
                "sk": f"{created or '0'}#{event_id}",
                "event_id": event_id,
                "run_id": run_id,
                "body_json": dumped,
                "expires_at": expires,
            }
        )
        self.table.put_item(
            Item={
                "pk": f"EVENT#{event_id}",
                "sk": "META",
                "run_id": run_id,
                "body_json": dumped,
                "expires_at": expires,
            }
        )

    def list_events(self, run_id: str) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        for item in self._query_pk(f"RUN#{run_id}", "EVENT#"):
            payload = self._event_payload(item)
            if payload:
                events.append(payload)
        return events

    def list_all_events(self) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in self._query_pk("EVENTS"):
            payload = self._event_payload(item)
            if not payload:
                continue
            event_id = str(payload.get("event_id") or "")
            if event_id:
                if event_id in seen:
                    continue
                seen.add(event_id)
            events.append(payload)
        for payload in self.list_events("default"):
            event_id = str(payload.get("event_id") or "")
            if event_id:
                if event_id in seen:
                    continue
                seen.add(event_id)
            events.append(payload)
        return events

    def get_event(self, run_id: str, event_id: str) -> dict[str, Any] | None:
        wanted = str(event_id or "").strip()
        if not wanted:
            return None
        item = self.table.get_item(
            Key={"pk": f"RUN#{run_id}", "sk": f"EVENT#{wanted}"},
            ConsistentRead=True,
        ).get("Item") or {}
        payload = self._event_payload(item)
        if payload:
            return payload
        indexed = self.table.get_item(
            Key={"pk": f"EVENT#{wanted}", "sk": "META"},
            ConsistentRead=True,
        ).get("Item") or {}
        return self._event_payload(indexed)

    def _event_payload(self, item: dict[str, Any] | None) -> dict[str, Any] | None:
        raw = (item or {}).get("body_json")
        if not raw:
            return None
        try:
            payload = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return None
        return payload if isinstance(payload, dict) else None

    def get_session(self, run_id: str) -> dict[str, Any]:
        item = self.table.get_item(Key={"pk": f"RUN#{run_id}", "sk": "SESSION"}).get("Item") or {}
        raw = item.get("body_json")
        if not raw:
            return {}
        payload = json.loads(raw)
        return payload if isinstance(payload, dict) else {}

    def save_session(self, run_id: str, session: dict[str, Any]) -> None:
        from api_server.runtime import ttl_epoch

        self.table.put_item(
            Item={
                "pk": f"RUN#{run_id}",
                "sk": "SESSION",
                "body_json": json.dumps(session),
                "expires_at": ttl_epoch(),
            }
        )

    def list_reference_titles(self, run_id: str) -> dict[str, Any]:
        titles: dict[str, Any] = {}
        for item in self._query_pk(f"RUN#{run_id}", "REF#"):
            key = str(item.get("sk") or "").removeprefix("REF#")
            raw = item.get("body_json")
            if not key or not raw:
                continue
            titles[key] = json.loads(raw)
        return titles

    def save_reference_titles(self, run_id: str, titles: dict[str, Any]) -> None:
        from api_server.runtime import ttl_epoch

        ttl = ttl_epoch()
        for item in self._query_pk(f"RUN#{run_id}", "REF#"):
            self.table.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
        for key, data in titles.items():
            self.table.put_item(
                Item={
                    "pk": f"RUN#{run_id}",
                    "sk": f"REF#{key}",
                    "body_json": json.dumps(data),
                    "expires_at": ttl,
                }
            )

    def clear_runtime(self, run_id: str) -> None:
        for item in self._query_pk(f"RUN#{run_id}"):
            sort_key = str(item.get("sk") or "")
            if sort_key in {"SESSION"} or sort_key.startswith("REF#"):
                continue
            self.table.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
        for item in self._query_pk("TITLE#clock", f"{run_id}:"):
            self.table.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})

    def _query_pk(self, pk: str, sk_prefix: str | None = None) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if sk_prefix:
            condition = Key("pk").eq(pk) & Key("sk").begins_with(sk_prefix)
        else:
            condition = Key("pk").eq(pk)
        query_kwargs: dict[str, Any] = {"KeyConditionExpression": condition}
        while True:
            response = self.table.query(**query_kwargs)
            items.extend(response.get("Items") or [])
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            query_kwargs["ExclusiveStartKey"] = last_key
        return items

    def put_provider_file(
        self, file_id: str, content: bytes, *, filename: str = "", aliases: tuple[str, ...] = ()
    ) -> None:
        from boto3.dynamodb.types import Binary

        token = str(file_id or "").strip()
        body = bytes(content or b"")
        if not token or not body:
            return
        name = str(filename or f"{token}.pdf").strip() or f"{token}.pdf"
        size = 300_000
        parts = [body[index : index + size] for index in range(0, len(body), size)]
        self.table.put_item(
            Item={
                "pk": f"FILE#{token}",
                "sk": "META",
                "filename": name,
                "part_count": len(parts),
            }
        )
        for index, chunk in enumerate(parts, start=1):
            self.table.put_item(
                Item={
                    "pk": f"FILE#{token}",
                    "sk": f"PART#{index}",
                    "part": index,
                    "body": Binary(chunk),
                }
            )
        for alias in aliases:
            key = str(alias or "").strip()
            if key and key != token:
                self.table.put_item(Item={"pk": f"FILE#{key}", "sk": "ALIAS", "target": token})

    def get_provider_file(self, file_id: str) -> tuple[str, bytes] | None:
        token = str(file_id or "").strip()
        if not token:
            return None
        item = self.table.get_item(Key={"pk": f"FILE#{token}", "sk": "META"}).get("Item") or {}
        if not item:
            alias = self.table.get_item(Key={"pk": f"FILE#{token}", "sk": "ALIAS"}).get("Item") or {}
            target = str(alias.get("target") or "").strip()
            if not target:
                return None
            return self.get_provider_file(target)
        name = str(item.get("filename") or f"{token}.pdf")
        chunks: list[tuple[int, bytes]] = []
        query_kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("pk").eq(f"FILE#{token}") & Key("sk").begins_with("PART#"),
        }
        while True:
            response = self.table.query(**query_kwargs)
            for row in response.get("Items") or []:
                payload = row.get("body")
                if isinstance(payload, (bytes, bytearray)):
                    body = bytes(payload)
                else:
                    body = bytes(getattr(payload, "value", b"") or b"")
                chunks.append((_as_int(row.get("part"), 0), body))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            query_kwargs["ExclusiveStartKey"] = last_key
        chunks.sort(key=lambda row: row[0])
        content = b"".join(part for _index, part in chunks)
        if not content:
            return None
        return name, content


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


DynamoStore = DynamoDbStore


def build_store(*, kind: str, path: Path, table_name: str, region: str) -> FixtureStore:
    if kind == "dynamodb":
        return DynamoDbStore(table_name, region)
    if kind == "memory":
        return MemoryStore()
    return FileStore(path)
