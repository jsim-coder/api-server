from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

from api_server.fixtures import match_sort_key, match_token
from api_server.openapi_load import Operation

SAMPLE_COUNT = 10
LOCAL_BASE_URL = "http://127.0.0.1:8010"
MAX_SCHEMA_DEPTH = 2

_STATES = ["NSW", "VIC", "QLD", "WA", "SA", "TAS", "NT", "ACT"]
_STREETS = ["Kent", "George", "Collins", "Queen", "King", "Elizabeth", "Bourke", "Pitt", "Murray", "Macquarie"]
_STREET_TYPES = ["Street", "Road", "Avenue", "Parade", "Lane", "Drive", "Place", "Court", "Way", "Crescent"]
_SUBURBS = ["Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide", "Hobart", "Darwin", "Canberra", "Parramatta", "Geelong"]
_POSTCODES = ["2000", "3000", "4000", "6000", "5000", "7000", "0800", "2600", "2150", "3220"]
_FIRST_NAMES = ["Alex", "Blake", "Casey", "Drew", "Eden", "Frankie", "Gray", "Harper", "Indigo", "Jules"]
_LAST_NAMES = ["Nguyen", "Singh", "Wilson", "Brown", "Taylor", "Martin", "Clark", "Walker", "Young", "King"]
_UNSET = object()


@dataclass(frozen=True)
class SampleCall:
    scenario: str
    status: int
    path_params: dict[str, str]
    query: dict[str, str]
    document: dict[str, Any]
    body: Any


@dataclass(frozen=True)
class MatchField:
    location: str
    name: str
    schema: dict[str, Any]


def resolve_pointer(spec: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/"):
        return {}
    node: Any = spec
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or part not in node:
            return {}
        node = node[part]
    return node if isinstance(node, dict) else {}


def resolved_schema(spec: dict[str, Any], schema: Any, seen: set[str] | None = None) -> dict[str, Any]:
    seen = seen or set()
    if not isinstance(schema, dict):
        return {}
    ref = schema.get("$ref")
    if isinstance(ref, str):
        if ref in seen:
            return {}
        return resolved_schema(spec, resolve_pointer(spec, ref), seen | {ref})
    if isinstance(schema.get("allOf"), list):
        merged: dict[str, Any] = {"type": "object", "properties": {}, "required": []}
        for part in schema["allOf"]:
            piece = resolved_schema(spec, part, seen)
            merged["properties"].update(piece.get("properties") or {})
            merged["required"].extend(piece.get("required") or [])
            if piece.get("enum"):
                merged["enum"] = piece["enum"]
            if piece.get("type"):
                merged["type"] = piece["type"]
            if piece.get("format"):
                merged["format"] = piece["format"]
        return merged
    return schema


def _operation_nodes(operation: Operation) -> tuple[dict[str, Any], dict[str, Any]]:
    spec = operation.spec
    raw = operation.path_template
    if str(spec.get("swagger", "")).startswith("2"):
        base = str(spec.get("basePath") or "").rstrip("/")
        if base and raw.startswith(base):
            raw = raw[len(base) :] or "/"
    item = (spec.get("paths") or {}).get(raw) or {}
    if not isinstance(item, dict):
        item = {}
    node = item.get(operation.method.lower()) or {}
    if not isinstance(node, dict):
        node = {}
    return item, node


def _parameter_schema(spec: dict[str, Any], param: dict[str, Any]) -> dict[str, Any]:
    if isinstance(param.get("schema"), dict):
        return resolved_schema(spec, param["schema"])
    schema = {key: param[key] for key in ("type", "enum", "format") if key in param}
    return resolved_schema(spec, schema)


def match_fields(operation: Operation) -> list[MatchField]:
    spec = operation.spec
    path_item, node = _operation_nodes(operation)
    found: list[MatchField] = []
    for raw in list(path_item.get("parameters") or []) + list(node.get("parameters") or []):
        param = raw
        if isinstance(raw, dict) and isinstance(raw.get("$ref"), str):
            param = resolve_pointer(spec, raw["$ref"])
        if not isinstance(param, dict):
            continue
        location = str(param.get("in") or "")
        name = str(param.get("name") or "")
        if not name:
            continue
        if location in {"path", "query"}:
            found.append(MatchField(location, name, _parameter_schema(spec, param)))
        elif location == "body":
            found.extend(_body_fields(spec, param.get("schema") or {}))
    body_schema = (((node.get("requestBody") or {}).get("content") or {}).get("application/json") or {}).get("schema")
    if isinstance(body_schema, dict):
        found.extend(_body_fields(spec, body_schema))
    return found


def _body_fields(spec: dict[str, Any], schema: dict[str, Any]) -> list[MatchField]:
    resolved = resolved_schema(spec, schema)
    fields: list[MatchField] = []
    for name, prop in (resolved.get("properties") or {}).items():
        prop_schema = resolved_schema(spec, prop)
        kind = prop_schema.get("type")
        if prop_schema.get("enum") or kind in {"string", "integer", "number"}:
            fields.append(MatchField("body", str(name), prop_schema))
    return fields


def _cycle(values: list[str], index: int) -> str:
    return values[(index - 1) % len(values)]


def sample_value(name: str, schema: dict[str, Any], index: int) -> Any:
    lowered = name.lower()
    enum = schema.get("enum")
    if isinstance(enum, list) and enum:
        if index == 0 and lowered == "status" and "Error" in enum:
            return "Error"
        return enum[(max(index, 1) - 1) % len(enum)]
    kind = schema.get("type") or "string"
    if index == 0 and lowered in {"displaystatus", "statusmessage"}:
        return "Fallback row. The call did not match a sample."
    if index == 0 and "clientreference" in lowered:
        return "FALLBACK"
    if index == 0 and lowered in {"titlereference", "documentreference", "lotplan"}:
        return "FALLBACK"
    if index == 0 and (lowered == "orderid" or lowered.endswith("id")) and kind == "integer":
        return 0
    if "parent" in lowered and kind == "integer":
        return 8000 + index
    if kind == "integer" and (lowered == "orderid" or lowered.endswith("id")):
        return 307120 + index
    if kind == "integer":
        return index
    if kind == "number":
        return float(40 + index) + 0.5
    if kind == "boolean":
        default = schema.get("default")
        if isinstance(default, bool) and index == 0:
            return default
        return index % 2 == 0
    if schema.get("format") == "date-time":
        day = 1 if index == 0 else index
        return f"2024-11-{day:02d}T11:21:47+10:00"
    if schema.get("format") == "date":
        day = 1 if index == 0 else index
        return f"2024-11-{day:02d}"
    if lowered == "state" or lowered.endswith("state"):
        return _STATES[(max(index, 1) - 1) % len(_STATES)]
    if "clientreference" in lowered:
        return f"AT{30120 + index}"
    if lowered == "retailerreference":
        return f"RET{30120 + index}"
    if lowered == "titlereference":
        return f"{1860 + index}/{1000000 + index}"
    if lowered == "documentreference":
        return f"DOC{3000 + index}"
    if lowered == "lotplan":
        return f"LP{100 + index}"
    if lowered in {"firstname"}:
        return _cycle(_FIRST_NAMES, max(index, 1))
    if lowered in {"middlename"}:
        return "Anne"
    if lowered in {"lastname"}:
        return _cycle(_LAST_NAMES, max(index, 1))
    if lowered in {"companyname"}:
        return f"Example Holdings {index} Pty Ltd"
    if lowered in {"streetname"}:
        return _cycle(_STREETS, max(index, 1))
    if lowered in {"streettype"}:
        return _cycle(_STREET_TYPES, max(index, 1))
    if lowered in {"suburb"}:
        return _cycle(_SUBURBS, max(index, 1))
    if lowered in {"postcode"}:
        return _cycle(_POSTCODES, max(index, 1))
    if lowered in {"propertyname"}:
        return f"Property {index}"
    if lowered in {"unitflatshopnumber", "division", "section", "block", "unit"}:
        return str(index)
    if lowered in {"displaystatus", "statusmessage"}:
        return f"Sample {index}"
    if "url" in lowered or lowered in {"href"} or schema.get("format") in {"uri", "url"}:
        return f"https://example.test/{name}/{index}"
    if "fee" in lowered or lowered.endswith("gst"):
        return float(40 + index) + 0.5
    if kind == "string":
        return f"{name}-{index}"
    return f"{name}-{index}"


def _coerce_echo(value: Any, schema: dict[str, Any]) -> Any:
    enum = schema.get("enum")
    if isinstance(enum, list) and enum and value not in enum:
        return _UNSET
    kind = schema.get("type")
    if kind == "integer" and not isinstance(value, bool):
        try:
            return int(value)
        except (TypeError, ValueError):
            return _UNSET
    if kind == "number" and not isinstance(value, bool):
        try:
            return float(value)
        except (TypeError, ValueError):
            return _UNSET
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        return str(value).lower() == "true"
    if isinstance(value, str):
        return value
    token = match_token(value)
    return token if token is not None else _UNSET


def _response_mode(node: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    responses = node.get("responses") or {}
    ok = responses.get("200") or responses.get("201") or responses.get(200) or responses.get(201) or {}
    if not isinstance(ok, dict):
        return None, "json"
    content = ok.get("content") or {}
    if isinstance(content, dict) and content:
        if "application/json" in content:
            schema = (content.get("application/json") or {}).get("schema")
            return schema if isinstance(schema, dict) else None, "json"
        return None, "binary"
    schema = ok.get("schema")
    return (schema if isinstance(schema, dict) else None), "json"


def example_from_schema(
    spec: dict[str, Any],
    schema: Any,
    index: int,
    echoed: dict[str, Any],
    depth: int = 0,
    stack: set[str] | None = None,
    name: str = "",
) -> Any:
    stack = stack or set()
    if not isinstance(schema, dict):
        return None
    ref = schema.get("$ref")
    if isinstance(ref, str):
        if ref in stack:
            return None
        return example_from_schema(spec, resolve_pointer(spec, ref), index, echoed, depth, stack | {ref}, name)
    resolved = resolved_schema(spec, schema)
    if name and name in echoed:
        coerced = _coerce_echo(echoed[name], resolved)
        if coerced is not _UNSET:
            return coerced
    kind = resolved.get("type")
    if kind == "array":
        if depth > MAX_SCHEMA_DEPTH:
            return []
        item = example_from_schema(spec, resolved.get("items") or {}, index, echoed, depth + 1, stack)
        return [] if item is None else [item]
    if kind == "object" or resolved.get("properties"):
        if depth > MAX_SCHEMA_DEPTH:
            return {}
        result: dict[str, Any] = {}
        for prop_name, prop in (resolved.get("properties") or {}).items():
            result[str(prop_name)] = example_from_schema(
                spec, prop, index, echoed, depth + 1, stack, str(prop_name)
            )
        return result
    return sample_value(name or "value", resolved, index)


def _echo_values(fields: list[MatchField], index: int) -> dict[str, Any]:
    echoed: dict[str, Any] = {}
    for field in fields:
        echoed[field.name] = sample_value(field.name, field.schema, index)
    return echoed


def response_body(operation: Operation, echoed: dict[str, Any], index: int) -> Any:
    _path_item, node = _operation_nodes(operation)
    schema, mode = _response_mode(node)
    if mode == "binary":
        payload: dict[str, Any] = {
            "message": "Contrived JSON stand-in. The live operation returns a binary file.",
        }
        for key in ("orderId", "clientReference"):
            if key in echoed:
                payload[key] = echoed[key]
        return payload
    if schema is None:
        return dict(echoed)
    return example_from_schema(operation.spec, schema, index, echoed)


def sample_calls(operation: Operation) -> list[SampleCall]:
    fields = match_fields(operation)
    if not fields:
        return [
            SampleCall(
                scenario="default",
                status=200,
                path_params={},
                query={},
                document={},
                body=response_body(operation, {}, 0),
            )
        ]
    calls: list[SampleCall] = []
    seen: set[str] = set()
    for index in range(1, SAMPLE_COUNT + 1):
        path_params: dict[str, str] = {}
        query: dict[str, str] = {}
        document: dict[str, Any] = {}
        echoed = _echo_values(fields, index)
        for field in fields:
            raw = echoed[field.name]
            token = match_token(raw)
            if token is None:
                continue
            if field.location == "path":
                path_params[field.name] = token
            elif field.location == "query":
                query[field.name] = token
            else:
                document[field.name] = raw
        key = match_sort_key(path_params, query, document)
        if key in seen:
            raise RuntimeError(f"Duplicate sample for {operation.method} {operation.path_template}: {key}")
        seen.add(key)
        calls.append(
            SampleCall(
                scenario=f"sample-{index:02d}",
                status=200,
                path_params=path_params,
                query=query,
                document=document,
                body=response_body(operation, echoed, index),
            )
        )
    calls.append(
        SampleCall(
            scenario="default",
            status=200,
            path_params={},
            query={},
            document={},
            body=response_body(operation, {}, 0),
        )
    )
    return calls


def call_url(path_template: str, path_params: dict[str, str], query: dict[str, str]) -> str:
    def replace(match: Any) -> str:
        name = match.group(1)
        return quote(path_params.get(name, match.group(0)), safe="")

    path = re.sub(r"\{([^/}]+)\}", replace, path_template)
    url = LOCAL_BASE_URL + path
    if query:
        url += "?" + urlencode(sorted(query.items()), quote_via=quote)
    return url


def plain_text(value: str, limit: int = 400) -> str:
    text = " ".join((value or "").replace("\r", " ").split())
    if len(text) > limit:
        return text[: limit - 3] + "..."
    return text


def json_cell(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
