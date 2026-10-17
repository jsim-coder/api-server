from __future__ import annotations

import json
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
    request: dict[str, str] = field(default_factory=dict)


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


def match_sort_key(path_params: dict[str, Any] | None, query: dict[str, Any] | None, request: dict[str, Any] | None) -> str:
    path_tokens = _tokens(path_params)
    query_tokens = _tokens(query)
    request_tokens = _tokens(request)
    if not path_tokens and not query_tokens and not request_tokens:
        return "DEFAULT"
    return json.dumps(
        {"path": path_tokens, "query": query_tokens, "request": request_tokens},
        sort_keys=True,
        separators=(",", ":"),
    )


def _satisfies(expected: dict[str, Any] | None, actual: dict[str, Any] | None) -> bool:
    expected_tokens = _tokens(expected)
    actual_tokens = _tokens(actual)
    return all(actual_tokens.get(key) == token for key, token in expected_tokens.items())


def constraint_count(fixture: Fixture) -> int:
    return len(_tokens(fixture.path_params)) + len(_tokens(fixture.query)) + len(_tokens(fixture.request))


def select_fixture(
    rows: list[Fixture],
    path_params: dict[str, Any] | None,
    query: dict[str, Any] | None,
    request: dict[str, Any] | None,
) -> Fixture | None:
    matches = [
        row
        for row in rows
        if _satisfies(row.path_params, path_params) and _satisfies(row.query, query) and _satisfies(row.request, request)
    ]
    if not matches:
        return None
    matches.sort(key=lambda row: (-constraint_count(row), row.scenario))
    return matches[0]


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
        request: dict[str, str] | None = None,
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
        return "", ""

    def save_webhook(self, url: str, payload: str) -> None:
        raise NotImplementedError

    def get_title_timing(self) -> tuple[int, int]:
        return 0, 0

    def save_title_timing(self, delay_seconds: int, min_gets: int) -> None:
        raise NotImplementedError

    def touch_title_order(self, order_id: str, *, now: float, increment_get: bool) -> tuple[float, int]:
        return now, 1 if increment_get else 0


class MemoryStore(FixtureStore):
    def __init__(self) -> None:
        self._rows: dict[str, list[Fixture]] = {}
        self._interests: list[str] = []
        self._webhook_url = ""
        self._webhook_payload = ""
        self._delay_seconds = 0
        self._min_gets = 0
        self._title_clocks: dict[str, dict[str, float | int]] = {}

    def list_interests(self) -> list[str]:
        return list(self._interests)

    def save_interests(self, interests: list[str]) -> None:
        self._interests = sorted(set(interests))

    def get_webhook(self) -> tuple[str, str]:
        return self._webhook_url, self._webhook_payload

    def save_webhook(self, url: str, payload: str) -> None:
        self._webhook_url = url
        self._webhook_payload = payload

    def get_title_timing(self) -> tuple[int, int]:
        return self._delay_seconds, self._min_gets

    def save_title_timing(self, delay_seconds: int, min_gets: int) -> None:
        self._delay_seconds = max(0, int(delay_seconds))
        self._min_gets = max(0, int(min_gets))

    def touch_title_order(self, order_id: str, *, now: float, increment_get: bool) -> tuple[float, int]:
        key = str(order_id).strip()
        clock = self._title_clocks.get(key)
        if clock is None:
            clock = {"started_at": now, "get_count": 0}
        if increment_get:
            clock["get_count"] = int(clock.get("get_count") or 0) + 1
        self._title_clocks[key] = clock
        return float(clock["started_at"]), int(clock["get_count"])

    def list_for_route(self, method: str, path_template: str) -> list[Fixture]:
        return list(self._rows.get(route_key(method, path_template), []))

    def get(
        self,
        method: str,
        path_template: str,
        query: dict[str, str] | None = None,
        *,
        path_params: dict[str, str] | None = None,
        request: dict[str, str] | None = None,
    ) -> Fixture | None:
        rows = self.list_for_route(method, path_template)
        if not rows:
            return None
        return select_fixture(rows, path_params or {}, query or {}, request or {})

    def put(self, fixture: Fixture) -> None:
        key = route_key(fixture.method, fixture.path_template)
        incoming = match_sort_key(fixture.path_params, fixture.query, fixture.request)
        rows = [
            row
            for row in self._rows.get(key, [])
            if match_sort_key(row.path_params, row.query, row.request) != incoming
        ]
        rows.append(fixture)
        self._rows[key] = rows

    def delete(self, method: str, path_template: str, sort_key: str) -> None:
        key = route_key(method, path_template)
        self._rows[key] = [
            row for row in self._rows.get(key, []) if match_sort_key(row.path_params, row.query, row.request) != sort_key
        ]


class FileStore(MemoryStore):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        self._load()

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
                self._webhook_url = str(hook.get("url") or "")
                self._webhook_payload = str(hook.get("payload") or "")
            timing = portal.get("title_timing")
            if isinstance(timing, dict):
                self._delay_seconds = _as_int(timing.get("delay_seconds"), 0)
                self._min_gets = _as_int(timing.get("min_gets"), 0)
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
                        request=_tokens(row.get("request") or {}),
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

    def save_title_timing(self, delay_seconds: int, min_gets: int) -> None:
        super().save_title_timing(delay_seconds, min_gets)
        self._write()

    def touch_title_order(self, order_id: str, *, now: float, increment_get: bool) -> tuple[float, int]:
        result = super().touch_title_order(order_id, now=now, increment_get=increment_get)
        self._write()
        return result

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
            "webhook": {"url": self._webhook_url, "payload": self._webhook_payload},
            "title_timing": {"delay_seconds": self._delay_seconds, "min_gets": self._min_gets},
            "title_clocks": self._title_clocks,
        }
        self.path.write_text(json.dumps(dumped, indent=2), encoding="utf-8")


class DynamoDbStore(FixtureStore):
    def __init__(self, table_name: str, region: str) -> None:
        self.table = boto3.resource("dynamodb", region_name=region).Table(table_name)

    def list_for_route(self, method: str, path_template: str) -> list[Fixture]:
        items: list[dict[str, Any]] = []
        query_kwargs: dict[str, Any] = {"KeyConditionExpression": Key("pk").eq(route_key(method, path_template))}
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
                    request=_tokens(request),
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
        request: dict[str, str] | None = None,
    ) -> Fixture | None:
        rows = self.list_for_route(method, path_template)
        if not rows:
            return None
        return select_fixture(rows, path_params or {}, query or {}, request or {})

    def put(self, fixture: Fixture) -> None:
        self.table.put_item(
            Item={
                "pk": route_key(fixture.method, fixture.path_template),
                "sk": match_sort_key(fixture.path_params, fixture.query, fixture.request),
                "status": fixture.status,
                "body_json": json.dumps(fixture.body),
                "path_params_json": json.dumps(_tokens(fixture.path_params)),
                "query_json": json.dumps(_tokens(fixture.query)),
                "request_json": json.dumps(_tokens(fixture.request)),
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
        item = self.table.get_item(Key={"pk": "ADMIN#portal", "sk": "webhook"}).get("Item") or {}
        return str(item.get("url") or ""), str(item.get("payload") or "")

    def save_webhook(self, url: str, payload: str) -> None:
        self.table.put_item(Item={"pk": "ADMIN#portal", "sk": "webhook", "url": url, "payload": payload})

    def get_title_timing(self) -> tuple[int, int]:
        item = self.table.get_item(Key={"pk": "ADMIN#portal", "sk": "title_timing"}).get("Item") or {}
        return _as_int(item.get("delay_seconds"), 0), _as_int(item.get("min_gets"), 0)

    def save_title_timing(self, delay_seconds: int, min_gets: int) -> None:
        self.table.put_item(
            Item={
                "pk": "ADMIN#portal",
                "sk": "title_timing",
                "delay_seconds": max(0, int(delay_seconds)),
                "min_gets": max(0, int(min_gets)),
            }
        )

    def touch_title_order(self, order_id: str, *, now: float, increment_get: bool) -> tuple[float, int]:
        key = str(order_id).strip()
        item = self.table.get_item(Key={"pk": "TITLE#clock", "sk": key}).get("Item") or {}
        started_at = float(item.get("started_at") or now)
        get_count = _as_int(item.get("get_count"), 0)
        if increment_get:
            get_count += 1
        self.table.put_item(
            Item={
                "pk": "TITLE#clock",
                "sk": key,
                "started_at": str(started_at),
                "get_count": get_count,
            }
        )
        return started_at, get_count


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return default


def build_store(*, kind: str, path: Path, table_name: str, region: str) -> FixtureStore:
    if kind == "dynamodb":
        return DynamoDbStore(table_name, region)
    if kind == "memory":
        return MemoryStore()
    return FileStore(path)
