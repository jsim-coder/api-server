from __future__ import annotations

import time
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api_server.admin_portal import handle_admin, is_admin_path, request_is_https
from api_server.engine import MockEngine, MockResponse
from api_server.fixtures import build_store
from api_server.settings import Settings, load_settings


LOCAL_ORIGINS = [
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "https://cybersensible.com",
    "https://www.cybersensible.com",
]


def create_app(settings: Settings | None = None, engine: MockEngine | None = None) -> FastAPI:
    resolved = settings or load_settings()
    store = build_store(
        kind=resolved.store,
        path=resolved.store_path,
        table_name=resolved.table_name,
        region=resolved.aws_region,
    )
    mock = engine or MockEngine(resolved, store)
    application = FastAPI(title="api-server", docs_url=None, redoc_url=None)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=LOCAL_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
    async def catch_all(request: Request, full_path: str) -> Response:
        path = f"/{full_path}"
        query = {key: value for key, value in request.query_params.multi_items()}
        headers = dict(request.headers)
        if is_admin_path(path):
            payload = await request.body()
            result = handle_admin(
                mock,
                request.method,
                path,
                query,
                headers,
                payload,
                request.headers.get("content-type", ""),
                https=request_is_https(headers) or mock.settings.hosted,
            )
            return _to_response(result)
        raw: Any = None
        if request.method not in {"GET", "HEAD"}:
            content_type = request.headers.get("content-type", "")
            if "application/json" in content_type:
                raw = await request.json()
            else:
                payload = await request.body()
                raw = payload.decode("utf-8", errors="replace") if payload else None
        started = time.perf_counter()
        result = mock.dispatch(request.method, path, query=query, headers=headers, body=raw)
        duration_ms = int((time.perf_counter() - started) * 1000)
        mock.record_client_call(
            request.method,
            path,
            query=query,
            headers=headers,
            body=raw,
            response=result,
            duration_ms=duration_ms,
        )
        return _to_response(result)

    return application


def _to_response(result: MockResponse) -> Response:
    if result.raw:
        response: Response = Response(content=result.body, status_code=result.status, headers=result.headers)
    else:
        response = JSONResponse(status_code=result.status, content=result.body, headers=result.headers)
    for cookie in result.cookies:
        response.headers.append("set-cookie", cookie)
    return response
