import csv
import json
from io import StringIO

from api_server.csv_templates import generate_template_csv, load_csv_into_store
from api_server.fixtures import Fixture
from api_server.openapi_load import load_specs, match_operation, operations_from_specs
from api_server.settings import Settings


def test_health_is_available_without_a_spec(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["capability_version"] == "1.0.0"
    assert body["simulator_mode"] == "enhanced"


def test_unknown_route_is_not_found(client) -> None:
    response = client.get("/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


def test_matched_route_without_fixture_is_not_implemented(client) -> None:
    response = client.get("/v1/my_route", params={"id": "x", "something": "y"})
    assert response.status_code == 501
    assert response.json()["error"] == "no_fixture"


def test_fixture_returns_enterprise_shaped_json(client, store) -> None:
    store.put(
        Fixture(
            method="GET",
            path_template="/v1/my_route",
            status=200,
            body={"id": "x", "something": "y"},
            query={"id": "x", "something": "y"},
            scenario="happy",
        )
    )
    response = client.get("/v1/my_route", params={"id": "x", "something": "y"})
    assert response.status_code == 200
    assert response.json() == {"id": "x", "something": "y"}


def test_default_fixture_used_when_query_does_not_match_exactly(client, store) -> None:
    store.put(
        Fixture(
            method="GET",
            path_template="/v1/my_route",
            status=200,
            body={"id": "default"},
            query={},
            scenario="default",
        )
    )
    response = client.get("/v1/my_route", params={"id": "other"})
    assert response.status_code == 200
    assert response.json() == {"id": "default"}


def test_swagger2_base_path_and_path_parameter(settings, store) -> None:
    operations = operations_from_specs(load_specs(settings.openapi_dir))
    matched = match_operation(operations, "GET", "/v1/items/abc-1")
    assert matched is not None
    assert matched.path_template == "/v1/items/{itemId}"
    store.put(
        Fixture(
            method="GET",
            path_template="/v1/items/{itemId}",
            status=200,
            body={"itemId": "abc-1"},
            query={},
            scenario="default",
        )
    )
    from fastapi.testclient import TestClient

    from api_server.app import create_app
    from api_server.engine import MockEngine

    client = TestClient(create_app(settings=settings, engine=MockEngine(settings, store)))
    response = client.get("/v1/items/abc-1")
    assert response.status_code == 200
    assert response.json() == {"itemId": "abc-1"}


def test_api_key_is_required_when_configured(settings, store) -> None:
    locked = Settings(
        openapi_dir=settings.openapi_dir,
        store=settings.store,
        store_path=settings.store_path,
        table_name="",
        api_key="test-key",
        aws_region=settings.aws_region,
    )
    from fastapi.testclient import TestClient

    from api_server.app import create_app
    from api_server.engine import MockEngine

    client = TestClient(create_app(settings=locked, engine=MockEngine(locked, store)))
    denied = client.get("/v1/my_route")
    assert denied.status_code == 401
    allowed = client.get("/v1/my_route", headers={"x-api-key": "test-key"})
    assert allowed.status_code == 501
    bearer = client.get("/v1/my_route", headers={"Authorization": "Bearer test-key"})
    assert bearer.status_code == 501


def test_hosted_mode_fails_closed_without_a_key(settings, store) -> None:
    hosted = Settings(
        openapi_dir=settings.openapi_dir,
        store=settings.store,
        store_path=settings.store_path,
        table_name="",
        api_key="",
        aws_region=settings.aws_region,
        hosted=True,
    )
    from fastapi.testclient import TestClient

    from api_server.app import create_app
    from api_server.engine import MockEngine

    client = TestClient(create_app(settings=hosted, engine=MockEngine(hosted, store)))
    denied = client.get("/v1/my_route")
    assert denied.status_code == 401
    health = client.get("/health")
    assert health.status_code == 200


def test_hosted_settings_require_an_api_key(tmp_path, repo_tests) -> None:
    from api_server.settings import load_settings

    try:
        load_settings(
            {
                "API_SERVER_STORE": "file",
                "API_SERVER_STORE_PATH": str(tmp_path / "store.json"),
                "API_SERVER_OPENAPI_DIR": str(repo_tests / "data"),
                "API_SERVER_HOSTED": "true",
            },
            root=tmp_path,
        )
    except RuntimeError as error:
        assert "API_SERVER_KEY" in str(error)
        return
    raise AssertionError("hosted mode must require an API key")


def test_csv_template_and_load_round_trip(settings, store) -> None:
    csv_text = generate_template_csv(settings.openapi_dir)
    assert "method,path,scenario,status,path_params,query,request,body" in csv_text
    assert "/v1/my_route" in csv_text
    rows = list(csv.DictReader(StringIO(csv_text)))
    mine = [row for row in rows if row["path"] == "/v1/my_route" and row["method"] == "GET"]
    assert len(mine) == 11
    assert sum(row["scenario"] == "default" for row in mine) == 1
    buffer = StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=["method", "path", "scenario", "status", "path_params", "query", "request", "body"],
    )
    writer.writeheader()
    writer.writerow(
        {
            "method": "GET",
            "path": "/v1/my_route",
            "scenario": "happy",
            "status": "200",
            "path_params": "{}",
            "query": json.dumps({"id": "x"}),
            "request": "{}",
            "body": json.dumps({"id": "x"}),
        }
    )
    count = load_csv_into_store(buffer.getvalue(), store)
    assert count == 1
    assert store.get("GET", "/v1/my_route", {"id": "x"}) is not None


def _generated_row(csv_text: str, method: str, path: str, scenario: str) -> dict[str, str]:
    for row in csv.DictReader(StringIO(csv_text)):
        if row["method"] == method and row["path"] == path and row["scenario"] == scenario:
            return row
    raise AssertionError(f"missing {method} {path} {scenario}")


def test_generated_query_row_and_fallback(client, settings, store) -> None:
    csv_text = generate_template_csv(settings.openapi_dir)
    load_csv_into_store(csv_text, store)
    sample = _generated_row(csv_text, "GET", "/v1/my_route", "sample-01")
    query = json.loads(sample["query"])
    response = client.get("/v1/my_route", params=query)
    assert response.status_code == 200
    assert response.json() == json.loads(sample["body"])
    fallback = _generated_row(csv_text, "GET", "/v1/my_route", "default")
    other = client.get("/v1/my_route", params={"id": "missing", "something": "missing"})
    assert other.status_code == 200
    assert other.json() == json.loads(fallback["body"])


def test_generated_path_param_selects_row(client, settings, store) -> None:
    csv_text = generate_template_csv(settings.openapi_dir)
    load_csv_into_store(csv_text, store)
    sample = _generated_row(csv_text, "GET", "/v1/items/{itemId}", "sample-01")
    item_id = json.loads(sample["path_params"])["itemId"]
    response = client.get(f"/v1/items/{item_id}")
    assert response.status_code == 200
    assert response.json() == json.loads(sample["body"])
    fallback = client.get("/v1/items/not-a-sample")
    assert fallback.status_code == 200
    assert fallback.json() == json.loads(_generated_row(csv_text, "GET", "/v1/items/{itemId}", "default")["body"])


def test_post_body_selects_the_most_specific_row(client, store) -> None:
    store.put(
        Fixture(
            method="POST",
            path_template="/v1/orders",
            status=200,
            body={"level": "state"},
            query={"state": "NSW"},
            scenario="state-only",
        )
    )
    store.put(
        Fixture(
            method="POST",
            path_template="/v1/orders",
            status=200,
            body={"level": "exact"},
            query={"state": "NSW"},
            request={"titleReference": "1863/1000001"},
            scenario="exact",
        )
    )
    exact = client.post(
        "/v1/orders",
        params={"state": "NSW"},
        json={"titleReference": "1863/1000001", "rush": True, "nested": {"ignored": True}},
    )
    assert exact.status_code == 200
    assert exact.json() == {"level": "exact"}
    broader = client.post("/v1/orders", params={"state": "NSW"}, json={"titleReference": "other"})
    assert broader.status_code == 200
    assert broader.json() == {"level": "state"}
    missing = client.post("/v1/orders", params={"state": "VIC"}, json={"titleReference": "1863/1000001"})
    assert missing.status_code == 501


def test_generated_post_body_matches_sample(client, settings, store) -> None:
    csv_text = generate_template_csv(settings.openapi_dir)
    load_csv_into_store(csv_text, store)
    sample = _generated_row(csv_text, "POST", "/v1/orders", "sample-01")
    response = client.post("/v1/orders", params=json.loads(sample["query"]), json=json.loads(sample["request"]))
    assert response.status_code == 200
    assert response.json() == json.loads(sample["body"])
    assert response.json()["titleReference"] == json.loads(sample["request"])["titleReference"]


def test_guide_has_browser_and_postman_calls(settings) -> None:
    from api_server.csv_templates import generate_guide_markdown

    guide = generate_guide_markdown(settings.openapi_dir)
    assert "http://127.0.0.1:8010/v1/my_route?" in guide
    assert "Postman:" in guide
    assert "/v1/orders" in guide


def test_infotrack_template_has_ten_samples_per_call() -> None:
    from api_server.settings import repo_root

    spec_dir = repo_root() / "openapi"
    if not any(spec_dir.glob("*.json")):
        return
    csv_text = generate_template_csv(spec_dir)
    grouped: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in csv.DictReader(StringIO(csv_text)):
        grouped.setdefault((row["method"], row["path"]), []).append(row)
    assert len(grouped) >= 20
    for group in grouped.values():
        assert len(group) == 11
        assert sum(row["scenario"] == "default" for row in group) == 1
        keys = [(row["path_params"], row["query"], row["request"]) for row in group]
        assert len(keys) == len(set(keys))


def test_title_pdf_is_served(tmp_path, store) -> None:
    from api_server.app import create_app
    from api_server.engine import MockEngine
    from api_server.openapi_load import Operation
    from fastapi.testclient import TestClient

    files = tmp_path / "title-files"
    files.mkdir()
    files.joinpath("2448722.pdf").write_bytes(b"%PDF-1.4 fixture")
    settings = Settings(
        openapi_dir=tmp_path,
        store="memory",
        store_path=tmp_path / "store.json",
        table_name="",
        api_key="",
        aws_region="ap-southeast-2",
        title_files_dir=files,
    )
    engine = MockEngine(
        settings,
        store,
        operations=[
            Operation(
                spec_name="lto",
                method="GET",
                path_template="/v3/api/files/{orderId}",
                operation_id="downloadFiles",
                spec={},
            )
        ],
    )
    response = TestClient(create_app(settings=settings, engine=engine)).get("/v3/api/files/2448722")
    assert response.status_code == 200
    assert response.content[:4] == b"%PDF"


def test_lambda_handler_health(monkeypatch, repo_tests) -> None:
    monkeypatch.setenv("API_SERVER_STORE", "file")
    monkeypatch.setenv("API_SERVER_STORE_PATH", str(repo_tests / "does-not-need-to-exist.json"))
    monkeypatch.setenv("API_SERVER_OPENAPI_DIR", str(repo_tests / "data"))
    import api_server.handler as handler_mod

    handler_mod._engine = None
    result = handler_mod.handler(
        {"rawPath": "/health", "requestContext": {"http": {"method": "GET"}}, "queryStringParameters": {}, "headers": {}},
        None,
    )
    assert result["statusCode"] == 200
    handler_mod._engine = None
