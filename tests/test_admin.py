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
    original = match_sort_key({}, {"id": "a", "something": "b"}, {}, "edit-me")
    saved = client.post(
        "/admin/route",
        data={
            "token": token,
            "method": "GET",
            "path": "/v1/my_route",
            "action": "save",
            "row_count": "1",
            "r0__scenario": "edit-me",
            "r0__status": "200",
            "r0__original": original,
            "r0__request__query__id": "c",
            "r0__request__query__something": "d",
            "r0__response__field__value": "new",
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
            "action": "save",
            "row_count": "1",
            "r0__original": match_sort_key({}, {"id": "a"}, {}, "temp"),
            "r0__delete": "1",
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
    monkeypatch.setenv("API_SERVER_ADMIN_SESSION_SECRET", "test-session-secret-value-32chars!")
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


def test_route_table_edits_request_and_keeps_nested_response(settings, store) -> None:
    store.put(
        Fixture(
            method="POST",
            path_template="/v1/orders",
            status=200,
            body={"clientReference": "OLD", "orderId": 307121, "data": {"address": "keep"}},
            query={"state": "NSW"},
            request={"clientReference": "OLD", "titleReference": "1861/1"},
            scenario="sample-01",
        )
    )
    client = _portal(settings, store)
    token = _sign_in(client)
    page = client.get("/admin/route", params={"method": "POST", "path": "/v1/orders"})
    assert page.status_code == 200
    assert "Request" in page.text
    assert "Response" in page.text
    assert "Place a sample order Creates a sample order from a title reference." in page.text
    assert "grid-scroll" in page.text
    assert "clientReference" in page.text
    original = match_sort_key(
        {}, {"state": "NSW"}, {"clientReference": "OLD", "titleReference": "1861/1"}, "sample-01"
    )
    saved = client.post(
        "/admin/route",
        data={
            "token": token,
            "method": "POST",
            "path": "/v1/orders",
            "action": "save",
            "row_count": "1",
            "r0__scenario": "sample-01",
            "r0__status": "200",
            "r0__original": original,
            "r0__request__query__state": "NSW",
            "r0__request__request__clientReference": "SAME",
            "r0__request__request__titleReference": "1861/1",
            "r0__response__field__clientReference": "SAME",
            "r0__response__field__orderId": "307121",
            "r0__response__field__data": json.dumps({"address": "keep"}),
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    row = store.get(
        "POST",
        "/v1/orders",
        {"state": "NSW"},
        request={"clientReference": "SAME", "titleReference": "1861/1"},
    )
    assert row is not None
    assert row.request["clientReference"] == "SAME"
    assert row.body["clientReference"] == "SAME"
    assert row.body["orderId"] == 307121
    assert row.body["data"] == {"address": "keep"}
    reused = store.get(
        "POST",
        "/v1/orders",
        {"state": "NSW"},
        request={"clientReference": "OLD", "titleReference": "1861/1"},
    )
    assert reused is not None
    assert reused.request["clientReference"] == "SAME"


def test_admin_pages_show_spec_forms_and_csv_export(settings, store) -> None:
    store.put(
        Fixture(
            method="GET",
            path_template="/v1/my_route",
            status=200,
            body={"value": "kept"},
            query={"id": "a", "something": "b"},
            scenario="edit-me",
        )
    )
    client = _portal(settings, store)
    denied = client.get("/admin/export", follow_redirects=False)
    assert denied.status_code == 303
    _sign_in(client)
    routes = client.get("/admin")
    assert "sample-v1.yaml" in routes.text
    assert "Export CSV" in routes.text
    table = client.get("/admin/route", params={"method": "GET", "path": "/v1/my_route"})
    assert "sample-v1.yaml GET /v1/my_route" in table.text
    assert "res-start" in table.text
    assert "Forms" in table.text
    forms = client.get("/admin/route", params={"method": "GET", "path": "/v1/my_route", "view": "forms"})
    assert "Request JSON" in forms.text
    assert "Response JSON" in forms.text
    assert "Table" in forms.text
    exported = client.get("/admin/export", params={"method": "GET", "path": "/v1/my_route"})
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    assert "attachment;" in exported.headers["content-disposition"]
    assert exported.text.splitlines()[0] == "scenario,status,request query id,request query something,response value"
    assert "edit-me,200,a,b,kept" in exported.text


def test_table_csv_upload_updates_the_open_api(settings, store) -> None:
    store.put(
        Fixture(
            method="POST",
            path_template="/v1/orders",
            status=200,
            body={"clientReference": "OLD", "orderId": 307121, "data": {"address": "keep"}},
            query={"state": "NSW"},
            request={"clientReference": "OLD", "titleReference": "1861/1"},
            scenario="sample-01",
        )
    )
    store.put(
        Fixture(
            method="POST",
            path_template="/v1/orders",
            status=200,
            body={"clientReference": "OTHER"},
            query={"state": "VIC"},
            request={"clientReference": "OTHER", "titleReference": "1861/2"},
            scenario="sample-02",
        )
    )
    client = _portal(settings, store)
    token = _sign_in(client)
    exported = client.get("/admin/export", params={"method": "POST", "path": "/v1/orders"})
    kept = [line for line in exported.text.splitlines() if not line.startswith("sample-02,")]
    edited = "\n".join(kept).replace("OLD", "SAME")
    uploaded = client.post(
        "/admin/route",
        data={
            "token": token,
            "method": "POST",
            "path": "/v1/orders",
            "action": "upload",
            "csv_text": edited,
        },
        follow_redirects=False,
    )
    assert uploaded.status_code == 303
    row = store.get(
        "POST",
        "/v1/orders",
        {"state": "NSW"},
        request={"clientReference": "SAME", "titleReference": "1861/1"},
    )
    assert row is not None
    assert row.body["clientReference"] == "SAME"
    assert row.body["orderId"] == 307121
    assert row.body["data"] == {"address": "keep"}
    assert store.get("POST", "/v1/orders", {"state": "VIC"}, request={"clientReference": "OTHER", "titleReference": "1861/2"}) is None


def test_forms_view_saves_a_row(settings, store) -> None:
    store.put(
        Fixture(
            method="GET",
            path_template="/v1/my_route",
            status=200,
            body={"value": "old"},
            query={"id": "a"},
            scenario="edit-me",
        )
    )
    client = _portal(settings, store)
    token = _sign_in(client)
    saved = client.post(
        "/admin/route",
        data={
            "token": token,
            "method": "GET",
            "path": "/v1/my_route",
            "action": "save-form",
            "original_key": match_sort_key({}, {"id": "a"}, {}, "edit-me"),
            "scenario": "edit-me",
            "status": "200",
            "path_params": "{}",
            "query": json.dumps({"id": "a"}),
            "request": "{}",
            "body": json.dumps({"value": "from-form"}),
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    assert "view=forms" in saved.headers["location"]
    assert client.get("/v1/my_route", params={"id": "a"}).json() == {"value": "from-form"}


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


def test_webhook_sits_between_the_route_lists_and_sends_the_payload(settings, store, monkeypatch) -> None:
    client = _portal(settings, store)
    denied = client.get("/admin/webhook", follow_redirects=False)
    assert denied.status_code == 303
    token = _sign_in(client)
    routes = client.get("/admin")
    main = routes.text.split("<main>", 1)[-1]
    assert main.index("APIs of interest") < main.index("Webhook") < main.index("All APIs")
    saved = client.post(
        "/admin/webhook",
        data={"token": token, "action": "save", "url": "https://callback.test/notify", "payload": '{"orderId": "1"}'},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    page = client.get("/admin/webhook")
    assert "https://callback.test/notify" in page.text
    assert "orderId" in page.text
    example = client.post(
        "/admin/webhook",
        data={"token": token, "action": "example-error", "url": "https://callback.test/notify", "payload": "{}"},
    )
    assert "The request could not be verified" in example.text
    sent: dict[str, str] = {}

    def capture(url: str, payload: str, secret: str = "", run_id: str = "") -> tuple[int, str]:
        sent["url"] = url
        sent["payload"] = payload
        sent["secret"] = secret
        sent["run_id"] = run_id
        return 202, '{"ok": true}'

    monkeypatch.setattr("api_server.admin_portal._post_callback", capture)
    result = client.post(
        "/admin/webhook",
        data={"token": token, "action": "send", "url": "https://callback.test/notify", "payload": '{"orderId": "307123"}'},
    )
    assert result.status_code == 200
    assert "HTTP 202" in result.text
    assert sent["url"] == "https://callback.test/notify"
    assert json.loads(sent["payload"])["orderId"] == "307123"
    registered = client.post(
        "/admin/webhook",
        data={
            "token": token,
            "action": "register",
            "url": "https://callback.test/v1/title/order/status",
            "titlealert_url": "https://callback.test/v1/title/alert/status",
        },
        follow_redirects=False,
    )
    assert registered.status_code == 303
    page = client.get("/admin/webhook")
    assert "https://callback.test/v1/title/alert/status" in page.text
    sent.clear()
    alerted = client.post(
        "/admin/webhook",
        data={
            "token": token,
            "action": "send-titlealert",
            "titlealert_url": "https://callback.test/v1/title/alert/status",
            "titlealert_payload": '{"orderId": "307201", "href": "https://example.test/titlealert/307201"}',
        },
    )
    assert alerted.status_code == 200
    assert sent["url"] == "https://callback.test/v1/title/alert/status"
    assert json.loads(sent["payload"])["orderId"] == "307201"
    rejected = client.post(
        "/admin/webhook",
        data={"token": token, "action": "send", "url": "http://169.254.169.254/latest", "payload": "{}"},
    )
    assert rejected.status_code == 400
    assert "not allowed" in rejected.text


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
    store.save_webhook("https://callback.test/notify", '{"orderId": "1"}')
    reloaded = FileStore(path)
    assert reloaded.list_interests() == ["GET /v1/my_route"]
    assert reloaded.get_webhook() == ("https://callback.test/notify", '{"orderId": "1"}')
    loaded = reloaded.get("GET", "/v1/my_route", {"id": "a"})
    assert loaded is not None
    assert loaded.body == {"value": "kept"}
