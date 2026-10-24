from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

CONTRACT_ID = "title-integration"
CONTRACT_VERSION = "1.0"
CAPABILITY_VERSION = "1.0.0"
RUNTIME_SIMULATOR_MODE = "enhanced"
RECOMMENDED_SIMULATOR_MODE = "strict"
M1_PATTERN_PREFIX = "M1O"


def contract_root() -> Path:
    return Path(__file__).resolve().parents[2] / "docs" / "contracts" / "title-integration" / "v1"


@lru_cache(maxsize=1)
def load_manifest() -> dict[str, Any]:
    return json.loads((contract_root() / "manifest.json").read_text(encoding="utf-8"))


def load_contract_json(name: str) -> dict[str, Any]:
    return json.loads((contract_root() / name).read_text(encoding="utf-8"))


def capability() -> dict[str, str]:
    return {
        "status": "ok",
        "contract_id": CONTRACT_ID,
        "contract_version": CONTRACT_VERSION,
        "capability_version": CAPABILITY_VERSION,
        "simulator_mode": RUNTIME_SIMULATOR_MODE,
    }


def file_id_from_url(url: str) -> str:
    token = str(url or "").strip()
    if "/files/" in token:
        token = token.rstrip("/").rsplit("/", 1)[-1]
    return "".join(ch for ch in token if ch.isalnum())
