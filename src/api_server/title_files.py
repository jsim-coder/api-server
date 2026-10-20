from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from api_server.fixtures import FixtureStore

DOWNLOAD_PLAN_NAME = "file_download_plan_with_titles.csv"


@dataclass(frozen=True)
class FilePlanRow:
    file_id: str
    order_id: str
    original_name: str


def file_id_from_url(url: str) -> str:
    token = str(url or "").strip()
    if "/files/" in token:
        name = urlparse(token).path.rstrip("/").rsplit("/", 1)[-1]
        token = name
    return re.sub(r"[^0-9A-Za-z]", "", token)


def load_file_plan(folder: Path) -> list[FilePlanRow]:
    path = Path(folder) / DOWNLOAD_PLAN_NAME
    if not path.is_file():
        return []
    rows: list[FilePlanRow] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for item in reader:
            file_id = file_id_from_url(str(item.get("file_url") or ""))
            if not file_id:
                continue
            rows.append(
                FilePlanRow(
                    file_id=file_id,
                    order_id=str(item.get("order_id") or "").strip(),
                    original_name=str(item.get("file") or "").strip(),
                )
            )
    return rows


def resolve_file_path(folder: Path, file_id: str, original_name: str = "") -> Path | None:
    direct = folder / f"{file_id}.pdf"
    if direct.is_file():
        return direct
    if original_name:
        named = folder / original_name
        if named.is_file():
            return named
    matches = sorted(folder.glob(f"*{file_id}*.pdf")) if folder.is_dir() else []
    return matches[0] if matches else None


def load_title_files_into_store(store: FixtureStore, folder: Path) -> int:
    if not folder.is_dir():
        return 0
    saved = 0
    seen: set[str] = set()
    for row in load_file_plan(folder):
        path = resolve_file_path(folder, row.file_id, row.original_name)
        if path is None:
            continue
        aliases = (row.order_id,) if row.order_id else ()
        store.put_provider_file(row.file_id, path.read_bytes(), filename=path.name, aliases=aliases)
        seen.add(row.file_id)
        saved += 1
    for path in sorted(folder.glob("*.pdf")):
        token = path.stem
        if token in seen:
            continue
        store.put_provider_file(token, path.read_bytes(), filename=path.name)
        saved += 1
    return saved
