from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from api_server.fixtures import Fixture, FixtureStore, scalar_fields
from api_server.openapi_load import Operation, extract_path_params, load_specs, match_operation, operations_from_specs
from api_server.settings import Settings

POST_TITLES = "/v3/api/national/titles"
GET_TITLE = "/v3/api/national/titles/{orderId}"
LATENCY_POST = {
    POST_TITLES,
    "/v3/api/national/titles/address",
    "/v3/api/national/titles/ownername",
    "/v3/api/national/titles/lotplan",
    "/v3/api/national/documents",
    "/v3/api/national/titles/titlealert",
}
LATENCY_GET = {
    GET_TITLE,
    "/v3/api/national/titles/address/{orderId}",
    "/v3/api/national/titles/ownername/{orderId}",
    "/v3/api/national/titles/lotplan/{orderId}",
    "/v3/api/national/documents/{orderId}",
    "/v3/api/national/titles/titlealert/{orderId}",
}


@dataclass(frozen=True)
class MockResponse:
    status: int
    body: Any
    headers: dict[str, str]
    raw: bool = False
    cookies: tuple[str, ...] = ()


JSON_HEADERS = {"content-type": "application/json"}


def _error(status: int, code: str, message: str) -> MockResponse:
    return MockResponse(status=status, body={"error": code, "message": message}, headers=JSON_HEADERS)


class MockEngine:
    def __init__(self, settings: Settings, store: FixtureStore, operations: list[Operation] | None = None) -> None:
        self.settings = settings
        self.store = store
        self.operations = operations if operations is not None else operations_from_specs(load_specs(settings.openapi_dir))

    def dispatch(
        self,
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        body: Any = None,
    ) -> MockResponse:
        path_only = path.split("?", 1)[0]
        if method.upper() == "GET" and path_only in {"/health", "/health/"}:
            return MockResponse(status=200, body={"status": "ok"}, headers=JSON_HEADERS)

        incoming = {str(key).lower(): str(value) for key, value in (headers or {}).items()}
        if self.settings.api_key:
            auth = incoming.get("authorization", "")
            presented = incoming.get("x-api-key") or ""
            if not presented and auth.lower().startswith("apikey "):
                presented = auth[7:].strip()
            if not presented and auth.lower().startswith("bearer "):
                presented = auth[7:].strip()
            if presented != self.settings.api_key:
                return _error(401, "unauthorized", "Missing or invalid API key.")

        operation = match_operation(self.operations, method, path_only)
        if operation is None:
            return _error(404, "not_found", "No OpenAPI operation matches this request.")

        path_params = extract_path_params(operation.path_template, path_only)
        incoming_query = dict(query or {})
        if "state" in incoming_query:
            incoming_query["state"] = incoming_query["state"].strip().upper()
        fixture = self.store.get(
            operation.method,
            operation.path_template,
            incoming_query,
            path_params=path_params,
            request=scalar_fields(body),
        )
        if fixture is None:
            return _error(
                501,
                "no_fixture",
                f"Operation {operation.operation_id} matches {operation.method} {operation.path_template} but no dummy response is loaded.",
            )
        response = MockResponse(status=fixture.status, body=fixture.body, headers=JSON_HEADERS)
        return self._apply_title_latency(operation, path_params, fixture, response)

    def _apply_title_latency(
        self,
        operation: Operation,
        path_params: dict[str, str],
        fixture: Fixture,
        response: MockResponse,
    ) -> MockResponse:
        if fixture.status != 200:
            return response
        if operation.path_template not in LATENCY_POST and operation.path_template not in LATENCY_GET:
            return response
        delay_seconds, min_gets = self.store.get_title_timing()
        if delay_seconds <= 0 and min_gets <= 0:
            return response
        body = fixture.body if isinstance(fixture.body, dict) else {}
        order_id = str(path_params.get("orderId") or body.get("orderId") or "").strip()
        if not order_id:
            return response
        now = time.time()
        increment_get = operation.method.upper() == "GET"
        started_at, get_count = self.store.touch_title_order(order_id, now=now, increment_get=increment_get)
        if operation.method.upper() == "POST":
            return MockResponse(status=200, body=_incomplete_title(body, "Pending"), headers=JSON_HEADERS)
        ready = (now - started_at) >= delay_seconds and get_count >= min_gets
        if ready:
            return response
        return MockResponse(status=200, body=_incomplete_title(body, "Waiting"), headers=JSON_HEADERS)


def _incomplete_title(source: dict[str, Any], status: str) -> dict[str, Any]:
    return {
        "fileUrl": None,
        "totalFee": source.get("totalFee", 0.0),
        "totalFeeGst": source.get("totalFeeGst", 0.0),
        "data": None,
        "orderId": source.get("orderId"),
        "dateOrdered": source.get("dateOrdered"),
        "dateCompleted": None,
        "status": status,
        "displayStatus": None,
        "statusMessage": status,
        "clientReference": source.get("clientReference"),
        "orderStatus": status,
    }
