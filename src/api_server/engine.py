from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from api_server.fixtures import FixtureStore, scalar_fields
from api_server.openapi_load import Operation, extract_path_params, load_specs, match_operation, operations_from_specs
from api_server.settings import Settings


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

        fixture = self.store.get(
            operation.method,
            operation.path_template,
            query or {},
            path_params=extract_path_params(operation.path_template, path_only),
            request=scalar_fields(body),
        )
        if fixture is None:
            return _error(
                501,
                "no_fixture",
                f"Operation {operation.operation_id} matches {operation.method} {operation.path_template} but no dummy response is loaded.",
            )
        return MockResponse(status=fixture.status, body=fixture.body, headers=JSON_HEADERS)
