from __future__ import annotations

import copy
import hashlib
import hmac
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from api_server.captures import POST_GET_TEMPLATES
from api_server.fixtures import Fixture, FixtureStore
from api_server.matching import AmbiguousMatch
from api_server.openapi_load import Operation, extract_path_params, load_specs, match_operation, operations_from_specs
from api_server.runtime import (
    alert_response_data,
    coerce_order_id,
    create_order_from_fixture,
    find_catalogue_title,
    find_order_for_reference,
    next_occurrence,
    occurrence_order_id,
    run_id_from,
    source_order_tokens,
    title_key,
    with_alert_change,
)
from api_server.session import classify_interaction, parse_client_reference, should_record_interaction, utc_now
from api_server.settings import Settings

COMPAT_PREFIXES = ("/service/au-api",)

POST_TITLES = "/v3/api/national/titles"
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
            return MockResponse(status=200, body={"status": "ok"}, headers=JSON_HEADERS)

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
            return self._title_file_response(path_only.rstrip("/").rsplit("/", 1)[-1])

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
                body_out = dict(simulated.get_body) if isinstance(simulated.get_body, dict) else simulated.get_body
                if simulated.kind == "alert" and isinstance(body_out, dict):
                    version, data = self.store.active_title_version(run_id, simulated.title_key)
                    alert_data = body_out.get("data") if isinstance(body_out.get("data"), dict) else {}
                    if not alert_data:
                        folio = simulated.title_key.split("#", 1)[-1]
                        alert_data = alert_response_data(folio, "ThreeMonth")
                    if data is not None and int(version or 0) > int(simulated.pinned_version or 0):
                        owner = str(data.get("owner") or data.get("titleReference") or "title").strip()
                        alert_data = with_alert_change(
                            alert_data,
                            description=f"Title change detected ({owner})",
                            identifier=str(version),
                        )
                    body_out = dict(body_out)
                    body_out["data"] = alert_data
                    body_out.setdefault("status", "Complete")
                    body_out.setdefault("statusMessage", "Complete")
                response = MockResponse(status=200, body=body_out, headers=JSON_HEADERS)
                return self._apply_title_latency(
                    operation, {"orderId": simulated.order_id}, None, response, run_id=run_id
                )
        is_title_search = operation.path_template == POST_TITLES
        is_title_alert = operation.path_template == "/v3/api/national/titles/titlealert"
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
            if (is_title_search or is_title_alert) and catalogue is not None:
                fixture = None
            else:
                return _error(409, "ambiguous_match", "More than one fixture matches this request.")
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
            kind = "alert" if "titlealert" in operation.path_template else "search"
            if kind == "search" and catalogue is not None:
                get_fixture = catalogue.fixture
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
            if data is None and get_fixture and isinstance(get_fixture.body, dict):
                data = copy.deepcopy(get_fixture.body.get("data"))
                if data is not None:
                    self.store.put_title_version(run_id, key, 1, data)
                    version = 1
            assigned_id = None
            source_id = catalogue.order_id if catalogue is not None else captured_id
            if source_id and kind in {"search", "alert"}:
                assigned_id = occurrence_order_id(source_id, next_occurrence(self.store, run_id, key))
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
            )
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
        delay_seconds, min_gets = self.store.get_title_timing()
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
    ) -> None:
        run_id = run_id_from(headers)
        session = self.store.get_session(run_id)
        if not session.get("enabled"):
            return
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
        parsed = parse_client_reference(
            str(request_body.get("clientReference") or response_body.get("clientReference") or "")
        )
        simulated = self.store.get_order(run_id, order_id)
        source_id = str(getattr(simulated, "source_order_id", "") or "")
        if not source_id:
            source_id = source_order_tokens(order_id)[-1] if order_id else ""
        file_stem = source_id or ("".join(ch for ch in order_id if ch.isdigit()) or order_id)
        file_name = f"{file_stem}.pdf" if file_stem else ""
        self.store.save_event(
            run_id,
            {
                "event_id": str(hashlib.sha256(f"{run_id}:{time.time()}:{path}:{order_id}".encode()).hexdigest()[:16]),
                "kind": "client",
                "interaction": classify_interaction(method, path),
                "at": utc_now(),
                "method": method.upper(),
                "path": path.split("?", 1)[0],
                "status_code": response.status,
                "order_status": str(response_body.get("status") or response_body.get("orderStatus") or ""),
                "order_id": order_id,
                "file_name": file_name,
                "client_reference": parsed["client_reference"],
                "client_id": parsed["client_id"],
                "session_key": parsed["session_key"],
                "state": state.upper(),
                "folio": folio,
                "title_key": title_key(state, folio) if folio else "",
            },
        )

    def _title_file_response(self, order_id: str) -> MockResponse:
        token = str(order_id or "").strip()
        if not token:
            return _error(400, "bad_request", "orderId is required.")
        name, body = self._load_title_file(token)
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

    def _load_title_file(self, token: str) -> tuple[str, bytes]:
        folder = Path(self.settings.title_files_dir)
        for candidate in source_order_tokens(token) or [token]:
            path = folder / f"{candidate}.pdf"
            if not path.is_file() and folder.is_dir():
                matches = sorted(folder.glob(f"*{candidate}*.pdf"))
                path = matches[0] if matches else path
            if path.is_file():
                return path.name, path.read_bytes()
            found = self.store.get_provider_file(candidate)
            if found is not None:
                return found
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
