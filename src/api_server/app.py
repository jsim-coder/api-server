from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api_server.engine import MockEngine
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
        query = {key: value for key, value in request.query_params.multi_items()}
        raw: Any = None
        if request.method not in {"GET", "HEAD"}:
            content_type = request.headers.get("content-type", "")
            if "application/json" in content_type:
                raw = await request.json()
            else:
                payload = await request.body()
                raw = payload.decode("utf-8", errors="replace") if payload else None
        result = mock.dispatch(
            request.method,
            f"/{full_path}",
            query=query,
            headers=dict(request.headers),
            body=raw,
        )
        return JSONResponse(status_code=result.status, content=result.body, headers=result.headers)

    return application
