from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    openapi_dir: Path
    store: str
    store_path: Path
    table_name: str
    api_key: str
    aws_region: str
    admin_password: str = ""
    admin_session_secret: str = ""
    hosted: bool = False
    webhook_secret: str = ""
    webhook_allowlist: tuple[str, ...] = ()
    title_files_dir: Path = Path("fixtures/title-files")


def load_settings(environ: dict[str, str] | None = None, *, root: Path | None = None) -> Settings:
    env = environ if environ is not None else os.environ
    base = root if root is not None else repo_root()
    store = (env.get("API_SERVER_STORE") or "file").strip().lower()
    table = (env.get("API_SERVER_TABLE") or "").strip()
    if store not in {"file", "dynamodb"}:
        raise RuntimeError("API_SERVER_STORE must be file or dynamodb.")
    if store == "dynamodb" and not table:
        raise RuntimeError("API_SERVER_TABLE is required when API_SERVER_STORE=dynamodb.")
    admin_password = (env.get("API_SERVER_ADMIN_PASSWORD") or "").strip()
    admin_session_secret = (env.get("API_SERVER_ADMIN_SESSION_SECRET") or "").strip()
    if admin_password and len(admin_session_secret) < 32:
        raise RuntimeError("API_SERVER_ADMIN_SESSION_SECRET must be at least 32 characters.")
    hosted = store == "dynamodb" or (env.get("API_SERVER_HOSTED") or "").strip().lower() in {"1", "true", "yes"}
    api_key = (env.get("API_SERVER_KEY") or "").strip()
    if hosted and not api_key:
        raise RuntimeError("API_SERVER_KEY is required in hosted mode.")
    allowlist = tuple(
        part.strip().lower()
        for part in (env.get("API_SERVER_WEBHOOK_ALLOWLIST") or "").split(",")
        if part.strip()
    )
    return Settings(
        openapi_dir=Path(env.get("API_SERVER_OPENAPI_DIR", str(base / "openapi"))),
        store=store,
        store_path=Path(env.get("API_SERVER_STORE_PATH", str(base / "fixtures" / "store.json"))),
        table_name=table,
        api_key=api_key,
        aws_region=(env.get("AWS_REGION") or env.get("AWS_DEFAULT_REGION") or "ap-southeast-2").strip(),
        admin_password=admin_password,
        admin_session_secret=admin_session_secret,
        hosted=hosted,
        webhook_secret=(env.get("API_SERVER_WEBHOOK_SECRET") or "").strip(),
        webhook_allowlist=allowlist,
        title_files_dir=Path(env.get("API_SERVER_TITLE_FILES", str(base / "fixtures" / "title-files"))),
    )
