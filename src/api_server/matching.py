from __future__ import annotations

import json
from typing import Any

IGNORED_REQUEST_KEYS = {"clientReference", "client_reference"}


class AmbiguousMatch(Exception):
    """More than one equally specific fixture matches the request."""


def without_ignored(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            if str(key) in IGNORED_REQUEST_KEYS:
                continue
            nested = without_ignored(item)
            if nested is None:
                continue
            cleaned[str(key)] = nested
        return cleaned
    if isinstance(value, list):
        return [without_ignored(item) for item in value]
    return value


def canonical_request(value: Any) -> str:
    return json.dumps(without_ignored(value), sort_keys=True, separators=(",", ":"), default=str)


def nested_satisfies(expected: Any, actual: Any) -> bool:
    expected = without_ignored(expected)
    actual = without_ignored(actual)
    if expected in ({}, [], None, ""):
        return True
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(key in actual and nested_satisfies(item, actual[key]) for key, item in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) > len(actual):
            return False
        return all(nested_satisfies(item, actual[index]) for index, item in enumerate(expected))
    return expected == actual


def nested_constraint_count(value: Any) -> int:
    value = without_ignored(value)
    if isinstance(value, dict):
        return sum(nested_constraint_count(item) for item in value.values())
    if isinstance(value, list):
        return sum(nested_constraint_count(item) for item in value)
    if value in (None, ""):
        return 0
    return 1


def _fixture_rank(row) -> tuple:
    from api_server.fixtures import constraint_count

    scenario = str(getattr(row, "scenario", "") or "")
    preferred = 0 if scenario.startswith("clone-") or scenario in {"catalogue-title", "address-clone"} else 1
    return (-constraint_count(row), preferred, scenario)


def select_fixture(rows, path_params, query, request):
    from api_server.fixtures import _satisfies

    matches = [
        row
        for row in rows
        if _satisfies(row.path_params, path_params)
        and _satisfies(row.query, query)
        and nested_satisfies(row.request, request or {})
    ]
    if not matches:
        return None
    matches.sort(key=_fixture_rank)
    return matches[0]
