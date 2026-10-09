from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Operation:
    spec_name: str
    method: str
    path_template: str
    operation_id: str
    spec: dict[str, Any]
    summary: str = ""
    description: str = ""


_PARAM = re.compile(r"\{[^/}]+\}")


def load_specs(openapi_dir: Path) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    if not openapi_dir.is_dir():
        return specs
    for path in sorted(openapi_dir.iterdir()):
        if path.suffix.lower() not in {".yaml", ".yml", ".json"}:
            continue
        text = path.read_text(encoding="utf-8")
        payload = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
        if not isinstance(payload, dict):
            continue
        payload["_file"] = path.name
        specs.append(payload)
    return specs


def operations_from_specs(specs: list[dict[str, Any]]) -> list[Operation]:
    found: list[Operation] = []
    for spec in specs:
        name = str(spec.get("_file") or spec.get("info", {}).get("title") or "spec")
        base = ""
        if str(spec.get("swagger", "")).startswith("2"):
            base = str(spec.get("basePath") or "").rstrip("/")
        paths = spec.get("paths") or {}
        if not isinstance(paths, dict):
            continue
        for raw_path, item in paths.items():
            if not isinstance(item, dict):
                continue
            full = f"{base}{raw_path}" if raw_path.startswith("/") else f"{base}/{raw_path}"
            if not full.startswith("/"):
                full = f"/{full}"
            for method, op in item.items():
                method_name = method.lower()
                if method_name not in {"get", "post", "put", "patch", "delete", "head"}:
                    continue
                if not isinstance(op, dict):
                    continue
                op_id = str(op.get("operationId") or f"{method_name}:{full}")
                found.append(
                    Operation(
                        spec_name=name,
                        method=method_name.upper(),
                        path_template=full,
                        operation_id=op_id,
                        spec=spec,
                        summary=str(op.get("summary") or item.get("summary") or "").strip(),
                        description=str(op.get("description") or item.get("description") or "").strip(),
                    )
                )
    return found


def path_template_regex(template: str) -> re.Pattern[str]:
    pieces: list[str] = []
    last = 0
    for match in _PARAM.finditer(template):
        pieces.append(re.escape(template[last : match.start()]))
        pieces.append(r"[^/]+")
        last = match.end()
    pieces.append(re.escape(template[last:]))
    return re.compile("^" + "".join(pieces) + "$")


def match_operation(operations: list[Operation], method: str, path: str) -> Operation | None:
    method_name = method.upper()
    path_only = path.split("?", 1)[0]
    if not path_only.startswith("/"):
        path_only = f"/{path_only}"
    for operation in operations:
        if operation.method != method_name:
            continue
        if path_template_regex(operation.path_template).match(path_only):
            return operation
    return None


def extract_path_params(template: str, path: str) -> dict[str, str]:
    path_only = path.split("?", 1)[0]
    if not path_only.startswith("/"):
        path_only = f"/{path_only}"
    names = [match.group(1) for match in re.finditer(r"\{([^/}]+)\}", template)]
    pieces: list[str] = []
    last = 0
    for match in re.finditer(r"\{([^/}]+)\}", template):
        pieces.append(re.escape(template[last : match.start()]))
        name = match.group(1)
        if name.isidentifier():
            pieces.append(f"(?P<{name}>[^/]+)")
        else:
            pieces.append(r"([^/]+)")
        last = match.end()
    pieces.append(re.escape(template[last:]))
    found = re.compile("^" + "".join(pieces) + "$").match(path_only)
    if found is None:
        return {}
    if names and all(name.isidentifier() for name in names):
        return {name: found.group(name) for name in names}
    return {name: found.group(index + 1) for index, name in enumerate(names)}
