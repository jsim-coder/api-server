from __future__ import annotations

import csv
import json
from io import StringIO
from pathlib import Path
from typing import Any

from api_server.examples import (
    LOCAL_BASE_URL,
    SAMPLE_COUNT,
    SampleCall,
    _operation_nodes,
    _response_mode,
    call_url,
    json_cell,
    match_fields,
    plain_text,
    sample_calls,
)
from api_server.fixtures import Fixture, FixtureStore, match_token
from api_server.openapi_load import Operation, load_specs, operations_from_specs

CSV_FIELDS = ["method", "path", "scenario", "status", "path_params", "query", "request", "body"]
_HIGHLIGHTS = ("orderId", "clientReference", "titleReference", "documentReference", "lotPlan", "status", "state")


def _rows_for_operation(operation: Operation) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for call in sample_calls(operation):
        rows.append(
            {
                "method": operation.method,
                "path": operation.path_template,
                "scenario": call.scenario,
                "status": str(call.status),
                "path_params": json_cell(call.path_params),
                "query": json_cell(call.query),
                "request": json_cell(call.document),
                "body": json_cell(call.body),
            }
        )
    return rows


def render_csv(operations: list[Operation]) -> str:
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for operation in operations:
        for row in _rows_for_operation(operation):
            writer.writerow(row)
    return buffer.getvalue()


def generate_template_csv(openapi_dir: Path) -> str:
    return render_csv(operations_from_specs(load_specs(openapi_dir)))


def _highlight(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    parts = [f"{key}={body[key]}" for key in _HIGHLIGHTS if key in body]
    return ", ".join(parts)


def _operation_intro(operation: Operation, node: dict[str, Any]) -> list[str]:
    summary = plain_text(str(node.get("summary") or ""))
    description = plain_text(str(node.get("description") or ""))
    lines = [f"## {operation.method} {operation.path_template}", ""]
    if summary:
        lines.append(summary)
        lines.append("")
    if description and description != summary:
        lines.append(description)
        lines.append("")
    fields = match_fields(operation)
    path_names = [field.name for field in fields if field.location == "path"]
    query_names = [field.name for field in fields if field.location == "query"]
    body_names = [field.name for field in fields if field.location == "body"]
    if path_names:
        lines.append("Path values: " + ", ".join(f"`{name}`" for name in path_names) + ".")
    if query_names:
        lines.append("Query string: " + ", ".join(f"`{name}`" for name in query_names) + ".")
    if body_names:
        lines.append("JSON fields that select the row: " + ", ".join(f"`{name}`" for name in body_names) + ".")
    if not path_names and not query_names and not body_names:
        lines.append("This call has no parameters, so every request returns the same row.")
    lines.append("")
    return lines


def _sample_section(operation: Operation, call: SampleCall, binary: bool) -> list[str]:
    url = call_url(operation.path_template, call.path_params, call.query)
    lines = [f"### {call.scenario}", ""]
    if operation.method == "GET":
        lines.append(f"Browser: `{url}`")
    else:
        lines.append(f"Postman: `{operation.method} {url}`")
        lines.append("")
        lines.append("Body type: raw JSON.")
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(call.document, indent=2, ensure_ascii=False, sort_keys=True))
        lines.append("```")
    if binary:
        lines.append("")
        lines.append("The live operation returns a file. This mock returns JSON.")
    highlight = _highlight(call.body)
    if highlight:
        lines.append("")
        lines.append(f"Response markers: {highlight}.")
    lines.append("")
    return lines


def _is_binary(operation: Operation) -> bool:
    _item, node = _operation_nodes(operation)
    _schema, mode = _response_mode(node)
    return mode == "binary"


def render_guide(spec: dict[str, Any], operations: list[Operation]) -> str:
    title = str((spec.get("info") or {}).get("title") or Path(str(spec.get("_file") or "spec")).stem)
    file_name = str(spec.get("_file") or "spec")
    lines = [
        f"# {title}",
        "",
        f"Plain-English calls for `{file_name}`. Each operation below has {SAMPLE_COUNT} contrived rows plus one fallback row.",
        "",
        f"Local base URL: `{LOCAL_BASE_URL}`",
        "",
        "After deploy, use the API Gateway base URL with the same path and query string. DynamoDB stores these rows and the Lambda chooses one the same way the local server does.",
        "",
        "## How a call picks a row",
        "",
        "The mock compares path values such as `{orderId}`, the query string, and the top-level JSON fields on a POST. Booleans and nested objects are not compared. The row whose stored values all equal the call wins. Empty `path_params`, `query`, and `request` is the fallback (`scenario` `default`). A call that matches none of the samples still returns that fallback, with `clientReference` `FALLBACK` where the response has that field.",
        "",
        "In Postman, set the body type to raw JSON. A browser can only send GET.",
        "",
        "Re-running the template generator replaces this file and the CSV.",
        "",
    ]
    first_get = next((operation for operation in operations if operation.method == "GET"), None)
    first_post = next((operation for operation in operations if operation.method != "GET"), None)
    if first_get or first_post:
        lines.extend(["## Start here", ""])
        if first_get:
            sample = next(call for call in sample_calls(first_get) if call.scenario == "sample-01")
            lines.append(f"GET in a browser: `{call_url(first_get.path_template, sample.path_params, sample.query)}`")
            lines.append("")
        if first_post:
            sample = next(call for call in sample_calls(first_post) if call.scenario == "sample-01")
            lines.append(f"POST in Postman: `{first_post.method} {call_url(first_post.path_template, sample.path_params, sample.query)}`")
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(sample.document, indent=2, ensure_ascii=False, sort_keys=True))
            lines.append("```")
            lines.append("")
    for operation in operations:
        calls = sample_calls(operation)
        _item, node = _operation_nodes(operation)
        lines.extend(_operation_intro(operation, node))
        binary = _is_binary(operation)
        for call in calls:
            if call.scenario == "default":
                continue
            lines.extend(_sample_section(operation, call, binary))
        if any(call.scenario == "default" for call in calls) and any(call.scenario != "default" for call in calls):
            lines.append("Any other values return the fallback row (`scenario` `default`).")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def generate_guide_markdown(openapi_dir: Path) -> str:
    parts: list[str] = []
    for spec in load_specs(openapi_dir):
        operations = operations_from_specs([spec])
        if operations:
            parts.append(render_guide(spec, operations))
    return "\n".join(parts)


def write_generated_files(openapi_dir: Path, templates_dir: Path, guides_dir: Path) -> list[Path]:
    written: list[Path] = []
    templates_dir.mkdir(parents=True, exist_ok=True)
    guides_dir.mkdir(parents=True, exist_ok=True)
    for spec in load_specs(openapi_dir):
        operations = operations_from_specs([spec])
        if not operations:
            continue
        stem = Path(str(spec.get("_file") or "spec")).stem
        csv_path = templates_dir / f"{stem}.csv"
        guide_path = guides_dir / f"{stem}.md"
        csv_path.write_text(render_csv(operations), encoding="utf-8")
        guide_path.write_text(render_guide(spec, operations), encoding="utf-8")
        written.extend([csv_path, guide_path])
    return written


def _object_tokens(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    tokens: dict[str, str] = {}
    for key, item in value.items():
        token = match_token(item)
        if token is not None:
            tokens[str(key)] = token
    return tokens


def fixtures_to_csv(fixtures: list[Fixture]) -> str:
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for fixture in fixtures:
        writer.writerow(
            {
                "method": fixture.method,
                "path": fixture.path_template,
                "scenario": fixture.scenario,
                "status": str(fixture.status),
                "path_params": json_cell(fixture.path_params),
                "query": json_cell(fixture.query),
                "request": json_cell(fixture.request),
                "body": json_cell(fixture.body),
            }
        )
    return buffer.getvalue()


def fixtures_from_csv(text: str) -> list[Fixture]:
    reader = csv.DictReader(StringIO(text))
    rows: list[Fixture] = []
    for row in reader:
        query = json.loads((row.get("query") or "{}").strip() or "{}")
        body = json.loads((row.get("body") or "null").strip() or "null")
        path_params = json.loads((row.get("path_params") or "{}").strip() or "{}")
        request = json.loads((row.get("request") or "{}").strip() or "{}")
        rows.append(
            Fixture(
                method=(row.get("method") or "GET").strip(),
                path_template=(row.get("path") or "").strip(),
                status=int((row.get("status") or "200").strip()),
                body=body,
                query=_object_tokens(query),
                scenario=(row.get("scenario") or "default").strip(),
                path_params=_object_tokens(path_params),
                request=_object_tokens(request),
            )
        )
    return rows


def load_csv_into_store(text: str, store: FixtureStore) -> int:
    rows = fixtures_from_csv(text)
    for fixture in rows:
        store.put(fixture)
    return len(rows)
