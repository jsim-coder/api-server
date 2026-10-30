from __future__ import annotations

import copy
import hashlib
import hmac
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from api_server.contract import capability
from api_server.captures import POST_GET_TEMPLATES
from api_server.fixtures import Fixture, FixtureStore
from api_server.matching import AmbiguousMatch
from api_server.openapi_load import Operation, extract_path_params, load_specs, match_operation, operations_from_specs
from api_server.address_clone import materialise_address_search, materialise_unknown_title
from api_server.runtime import (
    coerce_order_id,
    create_order_from_fixture,
    find_catalogue_title,
    find_order_for_reference,
    run_id_from,
    source_file_id_from_body,
    title_key,
)
from api_server.session import classify_interaction, parse_client_reference, should_record_interaction, utc_now
from api_server.transaction_logs import clip_log_value, public_headers
from api_server.settings import Settings

COMPAT_PREFIXES = ("/service/au-api",)

POST_TITLES = "/v3/api/national/titles"
POST_ADDRESS = "/v3/api/national/titles/address"
GET_TITLE = "/v3/api/national/titles/{orderId}"
GET_FILE = "/v3/api/files/{orderId}"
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
        for prefix in COMPAT_PREFIXES:
            if path_only == prefix or path_only.startswith(prefix + "/"):
                path_only = path_only[len(prefix) :] or "/"
                break
        if method.upper() == "GET" and path_only in {"/health", "/health/"}:
            return MockResponse(status=200, body=capability(), headers=JSON_HEADERS)

        incoming = {str(key).lower(): str(value) for key, value in (headers or {}).items()}
        if self.settings.hosted or self.settings.api_key:
            auth = incoming.get("authorization", "")
            presented = incoming.get("x-api-key") or ""
            if not presented and auth.lower().startswith("apikey "):
                presented = auth[7:].strip()
            if not presented and auth.lower().startswith("bearer "):
                presented = auth[7:].strip()
            if not self.settings.api_key or not _secrets_equal(presented, self.settings.api_key):
                return _error(401, "unauthorized", "Missing or invalid API key.")

        if method.upper() == "GET" and "/v3/api/files/" in path_only:
            return self._title_file_response(
                path_only.rstrip("/").rsplit("/", 1)[-1],
                run_id=run_id_from(headers),
            )

        operation = match_operation(self.operations, method, path_only)
        if operation is None:
            return _error(404, "not_found", "No OpenAPI operation matches this request.")

        path_params = extract_path_params(operation.path_template, path_only)
        incoming_query = dict(query or {})
        if "state" in incoming_query:
            incoming_query["state"] = incoming_query["state"].strip().upper()
        request_body = body if isinstance(body, dict) else {}
        run_id = run_id_from(headers)
        if operation.method.upper() == "GET" and path_params.get("orderId"):
            simulated = self.store.get_order(run_id, str(path_params["orderId"]))
            if simulated is not None:
                if str(simulated.get_template or "") != operation.path_template:
                    return _error(404, "not_found", "No order of that type exists for this id.")
                body_out = copy.deepcopy(simulated.get_body)
                response = MockResponse(status=200, body=body_out, headers=JSON_HEADERS)
                return self._apply_title_latency(
                    operation, {"orderId": simulated.order_id}, None, response, run_id=run_id
                )
        is_title_search = operation.path_template == POST_TITLES
        is_title_alert = operation.path_template == "/v3/api/national/titles/titlealert"
        is_address_search = operation.path_template == POST_ADDRESS
        cloned_address_get = None
        catalogue = find_catalogue_title(
            self.store,
            str(incoming_query.get("state") or request_body.get("state") or ""),
            str(request_body.get("titleReference") or ""),
        )
        try:
            fixture = self.store.get(
                operation.method,
                operation.path_template,
                incoming_query,
                path_params=path_params,
                request=request_body,
            )
        except AmbiguousMatch:
            fixture = None
        if fixture is None and is_title_alert and operation.method.upper() == "POST" and catalogue is None:
            catalogue = materialise_unknown_title(
                self.store,
                run_id=run_id,
                state=str(incoming_query.get("state") or request_body.get("state") or ""),
                folio=str(request_body.get("titleReference") or ""),
                files_dir=Path(self.settings.title_files_dir),
                request=request_body,
            )
        if fixture is None and operation.method.upper() == "POST" and (is_title_alert or is_title_search) and catalogue is not None:
            fixture = Fixture(
                method="POST",
                path_template=operation.path_template,
                status=200,
                body={
                    "status": "Pending",
                    "clientReference": str(request_body.get("clientReference") or ""),
                    "orderId": coerce_order_id(catalogue.order_id),
                },
                query=incoming_query,
                scenario="catalogue-title",
            )
        if fixture is None and is_address_search and operation.method.upper() == "POST":
            cloned = materialise_address_search(
                self.store,
                run_id=run_id,
                query=incoming_query,
                request=request_body,
                files_dir=Path(self.settings.title_files_dir),
            )
            fixture = cloned.post
            cloned_address_get = cloned.get
        if fixture is None:
            if is_title_alert:
                return _error(
                    501,
                    "no_fixture",
                    "No title search data matches that state and folio.",
                )
            return _error(
                501,
                "no_fixture",
                f"Operation {operation.operation_id} matches {operation.method} {operation.path_template} but no dummy response is loaded.",
            )
        if operation.method.upper() == "POST" and operation.path_template in POST_GET_TEMPLATES:
            get_template = POST_GET_TEMPLATES[operation.path_template][1]
            captured_id = str((fixture.body or {}).get("orderId") or "") if isinstance(fixture.body, dict) else ""
            if catalogue is not None:
                captured_id = catalogue.order_id
            if "titlealert" in operation.path_template:
                kind = "alert"
            elif is_address_search:
                kind = "address"
            else:
                kind = "search"
            if kind == "search" and catalogue is not None:
                get_fixture = catalogue.fixture
            elif cloned_address_get is not None:
                get_fixture = cloned_address_get
            else:
                get_fixture = _lookup_get_fixture(self.store, get_template, captured_id)
            folio = str(request_body.get("titleReference") or "")
            state = str(incoming_query.get("state") or "")
            key = title_key(state, folio)
            if (is_title_search or is_title_alert) and catalogue is None:
                return _error(501, "no_fixture", "No title search data matches that state and folio.")
            existing = find_order_for_reference(
                self.store,
                run_id,
                kind,
                key,
                str(request_body.get("clientReference") or ""),
            )
            if existing is not None:
                response = MockResponse(status=200, body=existing.post_body, headers=JSON_HEADERS)
                return self._apply_title_latency(
                    operation, {"orderId": existing.order_id}, fixture, response, run_id=run_id
                )
            version, data = self.store.active_title_version(run_id, key)
            if data is None and catalogue is not None:
                data = copy.deepcopy(catalogue.data)
                self.store.put_title_version(run_id, key, 1, data)
                version = 1
            if data is None and kind == "search" and get_fixture and isinstance(get_fixture.body, dict):
                data = copy.deepcopy(get_fixture.body.get("data"))
                if data is not None:
                    self.store.put_title_version(run_id, key, 1, data)
                    version = 1
            source_id = catalogue.order_id if catalogue is not None else captured_id
            assigned_id = self.store.allocate_order_id(run_id) if kind in {"search", "alert", "address"} else None
            source_file = source_file_id_from_body(get_fixture.body if get_fixture is not None else None)
            order = create_order_from_fixture(
                run_id=run_id,
                fixture=fixture,
                request=request_body,
                query=incoming_query,
                get_fixture=get_fixture,
                active_version=version,
                active_data=data if kind == "search" else None,
                kind=kind,
                get_template=get_template,
                order_id=assigned_id,
                source_order_id=source_id,
                source_file_id=source_file,
            )
            if kind == "address":
                order.skip_latency = True
            self.store.save_order(order)
            response = MockResponse(status=fixture.status, body=order.post_body, headers=JSON_HEADERS)
            return self._apply_title_latency(
                operation, {"orderId": order.order_id}, fixture, response, run_id=run_id
            )
        response = MockResponse(status=fixture.status, body=fixture.body, headers=JSON_HEADERS)
        return self._apply_title_latency(operation, path_params, fixture, response, run_id=run_id)

    def _apply_title_latency(
        self,
        operation: Operation,
        path_params: dict[str, str],
        fixture: Fixture | None,
        response: MockResponse,
        *,
        run_id: str,
    ) -> MockResponse:
        if fixture is not None and fixture.status != 200:
            return response
        if response.status != 200:
            return response
        if operation.path_template not in LATENCY_POST and operation.path_template not in LATENCY_GET:
            return response
        delay_seconds, min_gets = self.store.get_title_timing(run_id)
        if delay_seconds <= 0 and min_gets <= 0:
            return response
        body = response.body if isinstance(response.body, dict) else {}
        if not body and fixture is not None and isinstance(fixture.body, dict):
            body = fixture.body
        order_id = str(path_params.get("orderId") or body.get("orderId") or "").strip()
        if not order_id:
            return response
        simulated = self.store.get_order(run_id, order_id)
        if simulated is not None and getattr(simulated, "skip_latency", False):
            return response
        now = time.time()
        increment_get = operation.method.upper() == "GET"
        started_at, get_count = self.store.touch_title_order(
            f"{run_id}:{order_id}", now=now, increment_get=increment_get
        )
        if operation.method.upper() == "POST":
            return MockResponse(status=200, body=_incomplete_title(body, "Pending"), headers=JSON_HEADERS)
        ready = (now - started_at) >= delay_seconds and get_count >= min_gets
        if ready:
            return response
        return MockResponse(status=200, body=_incomplete_title(body, "Waiting"), headers=JSON_HEADERS)

    def record_client_call(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, str] | None,
        headers: dict[str, str] | None,
        body: Any,
        response: MockResponse,
        duration_ms: int = 0,
    ) -> None:
        run_id = run_id_from(headers)
        if not should_record_interaction(method, path, response.body):
            return
        request_body = body if isinstance(body, dict) else {}
        response_body = response.body if isinstance(response.body, dict) else {}
        order_id = str(
            response_body.get("orderId")
            or (path.rsplit("/", 1)[-1] if "/v3/api/" in path else "")
            or ""
        )
        folio = str(request_body.get("titleReference") or response_body.get("titleReference") or "")
        if not folio and isinstance(response_body.get("data"), dict):
            folio = str(response_body["data"].get("titleReference") or response_body["data"].get("folio") or "")
        state = str(
            (query or {}).get("state")
            or request_body.get("state")
            or response_body.get("state")
            or ""
        )
        if not state and isinstance(response_body.get("data"), dict):
            state = str(response_body["data"].get("state") or "")
        simulated = self.store.get_order(run_id, order_id)
        if simulated is not None and (not folio or not state):
            key = str(getattr(simulated, "title_key") or "")
            if "#" in key:
                key_state, key_folio = key.split("#", 1)
                state = state or key_state
                folio = folio or key_folio
        parsed = parse_client_reference(
            str(request_body.get("clientReference") or response_body.get("clientReference") or "")
        )
        source_file = str(getattr(simulated, "source_file_id", "") or "") if simulated is not None else ""
        source_id = str(getattr(simulated, "source_order_id", "") or "") if simulated is not None else ""
        file_stem = source_file or source_id or ("".join(ch for ch in order_id if ch.isdigit()) or order_id)
        file_name = f"{file_stem}.pdf" if file_stem else ""
        path_only = path.split("?", 1)[0]
        path_params: dict[str, str] = {}
        if method.upper() == "GET" and "/v3/api/" in path_only:
            tail = path_only.rstrip("/").rsplit("/", 1)[-1]
            if tail:
                path_params = {"orderId": tail}
        stored_body: Any
        if response.raw:
            size = len(response.body) if isinstance(response.body, (bytes, str)) else 0
            stored_body = f"<{size} bytes>"
        elif isinstance(response.body, dict):
            stored_body = response.body
        else:
            stored_body = response.body
        self.store.save_event(
            run_id,
            {
                "event_id": str(hashlib.sha256(f"{run_id}:{time.time()}:{path}:{order_id}".encode()).hexdigest()[:16]),
                "kind": "client",
                "interaction": classify_interaction(method, path),
                "at": utc_now(),
                "method": method.upper(),
                "path": path_only,
                "status_code": response.status,
                "duration_ms": max(0, int(duration_ms or 0)),
                "order_status": str(response_body.get("status") or response_body.get("orderStatus") or ""),
                "order_id": order_id,
                "file_name": file_name,
                "client_reference": parsed["client_reference"],
                "client_id": parsed["client_id"],
                "session_key": parsed["session_key"],
                "state": state.upper(),
                "folio": folio,
                "title_key": title_key(state, folio) if folio else "",
                "request": clip_log_value(
                    {
                        "method": method.upper(),
                        "path": path_only,
                        "query": dict(query or {}),
                        "path_params": path_params,
                        "headers": public_headers(headers),
                        "body": request_body,
                    }
                ),
                "response": clip_log_value(
                    {
                        "status_code": response.status,
                        "body": stored_body,
                    }
                ),
            },
        )

    def _title_file_response(self, order_id: str, *, run_id: str = "default") -> MockResponse:
        token = str(order_id or "").strip()
        if not token:
            return _error(400, "bad_request", "orderId is required.")
        name, body = self._load_title_file(token, run_id=run_id)
        if not body:
            return _error(404, "not_found", "No title file is loaded for that order.")
        return MockResponse(
            status=200,
            body=body,
            headers={
                "content-type": "application/pdf",
                "content-disposition": f'inline; filename="{name}"',
            },
            raw=True,
        )

    def _file_lookup_tokens(self, token: str, *, run_id: str) -> list[str]:
        tokens: list[str] = []
        for candidate in (token,):
            if candidate and candidate not in tokens:
                tokens.append(candidate)
        simulated = self.store.get_order(run_id, token)
        if simulated is not None:
            for candidate in (simulated.source_file_id, simulated.source_order_id):
                mapped = str(candidate or "").strip()
                if mapped and mapped not in tokens:
                    tokens.append(mapped)
        return tokens

    def _load_title_file(self, token: str, *, run_id: str = "default") -> tuple[str, bytes]:
        folder = Path(self.settings.title_files_dir)
        for candidate in self._file_lookup_tokens(token, run_id=run_id):
            found = self.store.get_provider_file(candidate)
            if found is not None:
                return found
            path = folder / f"{candidate}.pdf"
            if path.is_file():
                return path.name, path.read_bytes()
        return f"{token}.pdf", b""


def _lookup_get_fixture(store, get_template: str, order_id: str) -> Fixture | None:
    token = str(order_id or "").strip()
    if not token:
        return None
    try:
        return store.get("GET", get_template, {}, path_params={"orderId": token})
    except AmbiguousMatch:
        for row in store.list_for_route("GET", get_template):
            if str(row.path_params.get("orderId") or "") == token:
                return row
        return None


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


def _secrets_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(left.encode()).digest(), hashlib.sha256(right.encode()).digest())
