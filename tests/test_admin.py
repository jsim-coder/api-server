import csv
import json
from io import StringIO

from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.engine import MockEngine
from api_server.fixtures import FileStore, Fixture, match_sort_key
from api_server.settings import Settings


def _portal(settings: Settings, store):
    locked = Settings(
        openapi_dir=settings.openapi_dir,
        store=settings.store,
        store_path=settings.store_path,
        table_name="",
        api_key="",
        aws_region=settings.aws_region,
        admin_password="test-password",
        admin_session_secret="test-session-secret",
    )
    client = TestClient(create_app(settings=locked, engine=MockEngine(locked, store)))
    return client


def _csv_rows(rows: list[list[str]]) -> str:
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["method", "path", "scenario", "status", "path_params", "query", "request", "body"])
    writer.writerows(rows)
    return buffer.getvalue()


def _sign_in(client: TestClient) -> str:
    response = client.post(
        "/admin/login",
        data={"username": "admin", "password": "test-password"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    token = client.cookies.get("api_server_admin")
    assert token
    return token


def test_admin_is_unavailable_until_configured(client) -> None:
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 503
    assert "not configured" in response.text


def test_admin_sign_in_and_route_list(settings, store) -> None:
    client = _portal(settings, store)
    denied = client.get("/admin", follow_redirects=False)
    assert denied.status_code == 303
    assert denied.headers["location"] == "/admin/login"
    failed = client.post("/admin/login", data={"username": "admin", "password": "wrong"}, follow_redirects=False)
    assert failed.status_code == 401
    assert "api_server_admin" not in failed.cookies
    _sign_in(client)
    page = client.get("/admin")
    assert page.status_code == 200
    assert "/v1/my_route" in page.text
    assert "test-password" not in page.text


def test_save_updates_the_api_response(settings, store) -> None:
    store.put(
        Fixture(
            method="GET",
            path_template="/v1/my_route",
            status=200,
            body={"value": "old"},
            query={"id": "a", "something": "b"},
            scenario="edit-me",
        )
    )
    client = _portal(settings, store)
    token = _sign_in(client)
    original = match_sort_key({}, {"id": "a", "something": "b"}, {})
    saved = client.post(
        "/admin/route",
        data={
            "token": token,
            "method": "GET",
            "path": "/v1/my_route",
            "original_key": original,
            "scenario": "edit-me",
            "status": "200",
            "path_params": "{}",
            "query": json.dumps({"id": "c", "something": "d"}),
            "request": "{}",
            "body": json.dumps({"value": "new"}),
            "action": "save",
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    old = client.get("/v1/my_route", params={"id": "a", "something": "b"})
    assert old.status_code == 501
    new = client.get("/v1/my_route", params={"id": "c", "something": "d"})
    assert new.status_code == 200
    assert new.json() == {"value": "new"}


def test_delete_removes_the_row(settings, store) -> None:
    store.put(
        Fixture(
            method="GET",
            path_template="/v1/my_route",
            status=200,
            body={"value": "gone"},
            query={"id": "a"},
            scenario="temp",
        )
    )
    client = _portal(settings, store)
    token = _sign_in(client)
    deleted = client.post(
        "/admin/route",
        data={
            "token": token,
            "method": "GET",
            "path": "/v1/my_route",
            "original_key": match_sort_key({}, {"id": "a"}, {}),
            "action": "delete",
        },
        follow_redirects=False,
    )
    assert deleted.status_code == 303
    assert client.get("/v1/my_route", params={"id": "a"}).status_code == 501


def test_csv_upload_updates_only_the_open_route(settings, store) -> None:
    client = _portal(settings, store)
    token = _sign_in(client)
    csv_text = _csv_rows(
        [
            ["GET", "/v1/my_route", "from-csv", "200", "{}", json.dumps({"id": "csv"}), "{}", json.dumps({"from": "csv"})],
            ["GET", "/v1/orders", "ignored", "200", "{}", "{}", "{}", json.dumps({"no": "thanks"})],
        ]
    )
    uploaded = client.post(
        "/admin/route",
        data={
            "token": token,
            "method": "GET",
            "path": "/v1/my_route",
            "action": "upload",
            "csv_text": csv_text,
        },
        follow_redirects=False,
    )
    assert uploaded.status_code == 303
    assert client.get("/v1/my_route", params={"id": "csv"}).json() == {"from": "csv"}
    assert store.get("GET", "/v1/orders", {}) is None


def test_csv_file_upload_on_the_route_list(settings, store) -> None:
    client = _portal(settings, store)
    token = _sign_in(client)
    csv_text = _csv_rows(
        [["GET", "/v1/my_route", "file", "200", "{}", json.dumps({"id": "file"}), "{}", json.dumps({"from": "file"})]]
    )
    uploaded = client.post(
        "/admin/upload",
        data={"token": token},
        files={"csv": ("rows.csv", csv_text, "text/csv")},
        follow_redirects=False,
    )
    assert uploaded.status_code == 303
    assert client.get("/v1/my_route", params={"id": "file"}).json() == {"from": "file"}


def test_lambda_admin_login_sets_a_cookie(monkeypatch, repo_tests) -> None:
    monkeypatch.setenv("API_SERVER_STORE", "file")
    monkeypatch.setenv("API_SERVER_STORE_PATH", str(repo_tests / "does-not-need-to-exist.json"))
    monkeypatch.setenv("API_SERVER_OPENAPI_DIR", str(repo_tests / "data"))
    monkeypatch.setenv("API_SERVER_ADMIN_PASSWORD", "test-password")
    monkeypatch.setenv("API_SERVER_ADMIN_SESSION_SECRET", "test-session-secret")
    import api_server.handler as handler_mod

    handler_mod._engine = None
    result = handler_mod.handler(
        {
            "rawPath": "/admin/login",
            "requestContext": {"http": {"method": "POST"}},
            "queryStringParameters": {},
            "headers": {"content-type": "application/x-www-form-urlencoded", "x-forwarded-proto": "https"},
            "body": "username=admin&password=test-password",
            "isBase64Encoded": False,
        },
        None,
    )
    assert result["statusCode"] == 303
    assert result["cookies"]
    assert "Secure" in result["cookies"][0]
    token = result["cookies"][0].split(";", 1)[0]
    page = handler_mod.handler(
        {
            "rawPath": "/admin",
            "requestContext": {"http": {"method": "GET"}},
            "queryStringParameters": {},
            "headers": {"x-forwarded-proto": "https"},
            "cookies": [token],
            "isBase64Encoded": False,
        },
        None,
    )
    assert page["statusCode"] == 200
    assert "/v1/my_route" in page["body"]
    handler_mod._engine = None


def test_route_list_shows_summary_and_description(settings, store) -> None:
    client = _portal(settings, store)
    _sign_in(client)
    page = client.get("/admin")
    assert page.status_code == 200
    assert "Place a sample order" in page.text
    assert "Creates a sample order from a title reference." in page.text


def test_interest_tick_moves_a_route_above_the_line(settings, store) -> None:
    client = _portal(settings, store)
    token = _sign_in(client)
    before = client.get("/admin")
    assert before.text.index("All APIs") < before.text.index("/v1/my_route")
    assert "Tick a route below" in before.text
    saved = client.post(
        "/admin/interest",
        data={"token": token, "method": "GET", "path": "/v1/my_route", "selected": "1"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    page = client.get("/admin")
    assert page.text.index("/v1/my_route") < page.text.index("All APIs")
    assert page.text.index("All APIs") < page.text.index("/v1/orders")
    untouched = client.get("/v1/my_route", params={"id": "a", "something": "b"})
    assert untouched.status_code == 501
    cleared = client.post(
        "/admin/interest",
        data={"token": token, "method": "GET", "path": "/v1/my_route", "selected": "0"},
        follow_redirects=False,
    )
    assert cleared.status_code == 303
    after = client.get("/admin")
    assert after.text.index("All APIs") < after.text.index("/v1/my_route")


def test_interest_rejects_an_unknown_route(settings, store) -> None:
    client = _portal(settings, store)
    token = _sign_in(client)
    rejected = client.post(
        "/admin/interest",
        data={"token": token, "method": "GET", "path": "/v1/missing", "selected": "1"},
    )
    assert rejected.status_code == 200
    assert "not in the OpenAPI file" in rejected.text
    assert store.list_interests() == []


def test_file_store_keeps_interests_apart_from_fixture_rows(tmp_path) -> None:
    path = tmp_path / "store.json"
    store = FileStore(path)
    store.put(
        Fixture(
            method="GET",
            path_template="/v1/my_route",
            status=200,
            body={"value": "kept"},
            query={"id": "a"},
            scenario="kept",
        )
    )
    store.save_interests(["GET /v1/my_route"])
    reloaded = FileStore(path)
    assert reloaded.list_interests() == ["GET /v1/my_route"]
    loaded = reloaded.get("GET", "/v1/my_route", {"id": "a"})
    assert loaded is not None
    assert loaded.body == {"value": "kept"}
