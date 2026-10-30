from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.engine import MockEngine
from api_server.fixtures import FileStore, Fixture
from api_server.openapi_load import load_specs, operations_from_specs
from api_server.session import (
    apply_title_field_change,
    end_test_session,
    parse_client_reference,
    start_test_session,
    stop_test_session,
    trigger_registered_alert,
)
from api_server.settings import repo_root


def _client(settings, store):
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    return TestClient(create_app(settings=settings, engine=MockEngine(settings, store, operations)))


def _seed_title(store) -> None:
    data = {
        "state": "NSW",
        "titleReference": "3/SP3434",
        "owner": "Existing owner",
        "dealings": {"registeredDealings": {"mortgages": [], "interests": [], "caveats": []}},
        "unregisteredDealings": [],
    }
    store.put(
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles",
            status=200,
            body={"orderId": 2448718, "clientReference": "captured", "status": "Pending", "data": None},
            query={"state": "NSW"},
            scenario="title",
            request={"titleReference": "3/SP3434", "titleType": "CertificateOfTitle"},
        )
    )
    store.put(
        Fixture(
            method="GET",
            path_template="/v3/api/national/titles/{orderId}",
            status=200,
            body={"orderId": 2448718, "clientReference": "captured", "status": "Complete", "data": data},
            query={},
            scenario="title",
            path_params={"orderId": "2448718"},
        )
    )
    store.put(
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles/titlealert",
            status=200,
            body={"orderId": 1, "status": "Complete", "clientReference": "captured"},
            query={"state": "NSW"},
            scenario="alert",
            request={"titleReference": "3/SP3434"},
        )
    )
    store.put(
        Fixture(
            method="GET",
            path_template="/v3/api/national/titles/titlealert/{orderId}",
            status=200,
            body={"orderId": 1, "status": "Complete", "data": data},
            query={},
            scenario="alert",
            path_params={"orderId": "1"},
        )
    )


def _portal(settings, store):
    from api_server.settings import Settings

    locked = Settings(
        openapi_dir=repo_root() / "openapi",
        store=settings.store,
        store_path=settings.store_path,
        table_name="",
        api_key="",
        aws_region=settings.aws_region,
        admin_password="test-password",
        admin_session_secret="test-session-secret-value-32chars!!",
    )
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    client = TestClient(create_app(settings=locked, engine=MockEngine(locked, store, operations)))
    signed = client.post(
        "/admin/login",
        data={"username": "admin", "password": "test-password"},
        follow_redirects=False,
    )
    assert signed.status_code == 303
    assert signed.headers["location"].endswith("/admin/test")
    token = client.cookies.get("api_server_admin")
    assert token
    return client, token


def test_start_session_copies_catalogue_and_reset_restores_change(settings, store) -> None:
    _seed_title(store)
    start_test_session(store)
    session = store.get_session("default")
    assert session["enabled"] is True
    assert "NSW#3/SP3434" in store.list_reference_titles("default")
    version, data = store.active_title_version("default", "NSW#3/SP3434")
    assert version == 1
    assert data["owner"] == "Existing owner"
    mutated, dealing = apply_title_field_change(data, "mortgages")
    store.put_title_version("default", "NSW#3/SP3434", 2, mutated)
    assert dealing["dealingNo"].startswith("MIT")
    from api_server.session import reset_test_session

    reset_test_session(store)
    version, restored = store.active_title_version("default", "NSW#3/SP3434")
    assert version == 1
    assert not restored.get("mortgages")
    assert store.list_orders("default") == []


def test_trigger_mutates_mortgage_and_creates_search_order(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    start_test_session(store)
    search = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "REF-1"},
    )
    assert search.status_code == 200
    alert = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={"titleReference": "3/SP3434", "clientReference": "REF-1", "subscriptionPeriod": "SixMonth"},
    )
    assert alert.status_code == 200
    engine = MockEngine(settings, store, operations_from_specs(load_specs(repo_root() / "openapi")))
    result = trigger_registered_alert(engine, title_key_value="NSW#3/SP3434", field="caveats")
    assert result["ok"] is True
    changed = client.get(f"/v3/api/national/titles/{result['order_id']}")
    assert changed.status_code == 200
    payload = changed.json()["data"]
    assert payload["caveats"]
    assert payload["caveats"][-1]["description"].startswith("InfoTrack Test")
    assert payload["dealings"]["registeredDealings"]["caveats"]
    webhook = result["payload"]
    assert webhook["orderStatus"] == "Complete"
    assert webhook["testRunId"] == "default"
    assert webhook["changeField"] == "caveats"
    alert_hook = result["alert_payload"]
    assert "/titlealert/" in str(alert_hook.get("href") or "")
    assert "data" not in alert_hook
    alert_get = client.get(f"/v3/api/national/titles/titlealert/{alert.json()['orderId']}")
    assert any(row.get("identifier") == webhook["changeRecord"]["dealingNo"] for row in alert_get.json()["data"]["changes"])


def test_session_records_client_title_calls(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    start_test_session(store)
    posted = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "LOG-1"},
    )
    client.get(f"/v3/api/national/titles/{posted.json()['orderId']}")
    kinds = [event.get("interaction") or event.get("kind") for event in store.list_events("default")]
    assert "search" in kinds
    assert "poll" in kinds
    assert any(event.get("client_reference") == "LOG-1" for event in store.list_events("default"))


def test_transaction_logs_record_without_test_session(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    assert not store.get_session("default").get("enabled")
    posted = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "NO-SESSION"},
    )
    assert posted.status_code == 200
    assert any(event.get("client_reference") == "NO-SESSION" for event in store.list_events("default"))


def test_file_store_keeps_session_until_cleared(settings, tmp_path) -> None:
    path = tmp_path / "store.json"
    store = FileStore(path)
    _seed_title(store)
    start_test_session(store)
    again = FileStore(path)
    session = again.get_session("default")
    assert session["enabled"] is True
    assert again.list_reference_titles("default")["NSW#3/SP3434"]["titleReference"] == "3/SP3434"


def test_infotrack_test_control_panel(settings, store) -> None:
    _seed_title(store)
    client, token = _portal(settings, store)
    home = client.get("/admin")
    assert "InfoTrack simulator" in home.text
    page = client.get("/admin/test")
    assert page.status_code == 200
    main = page.text.split("<main>", 1)[-1]
    assert main.find("<h1>Transaction Logs</h1>") < main.find("<h1>InfoTrack simulator</h1>")
    assert 'href="/admin/transaction-logs"' in page.text
    assert "When" in page.text
    assert "Duration" in page.text
    assert "Configure and Start Test Session" in page.text
    assert "Start Test Session" in page.text
    assert "Observe as backend" in page.text
    assert "Title searches" in page.text
    assert "Set Webhook" in page.text
    assert "Reset created titles" in page.text
    assert "Stop test Session" in page.text
    assert "clear data" in page.text
    started = client.post("/admin/test", data={"token": token, "action": "start"}, follow_redirects=False)
    assert started.status_code == 303
    assert started.headers["location"].endswith("/admin/test?started=1")
    panel = client.get("/admin/test")
    assert "Session live" in panel.text
    assert "Session assets" not in panel.text
    assert "Reset created titles" in panel.text
    assert "https://dbonyecxm6.execute-api.ap-southeast-2.amazonaws.com/api/webhooks/v1/title/order/status" in panel.text
    assert "http://127.0.0.1:8000/api/webhooks/v1/title/order/status" in panel.text
    assert "cybersensible.com/api/webhooks" not in panel.text
    assert "/v1/title/alert/status" not in panel.text
    stopped = client.post("/admin/test", data={"token": token, "action": "stop"}, follow_redirects=False)
    assert stopped.headers["location"].endswith("/admin/test?stopped=1")
    assert store.get_session("default")["enabled"] is False
    assert store.list_reference_titles("default")


def test_parse_mitigate_client_key() -> None:
    parsed = parse_client_reference("M1O3000002R440CC4E2CAB8485E996CE86D8F0E8A35")
    assert parsed["client_id"] == "000002"
    assert parsed["session_key"] == "440CC4E2CAB8485E996CE86D8F0E8A35"
    assert parsed["workspace"] == "3"


def test_stop_keeps_data_and_clear_wipes(settings, store) -> None:
    _seed_title(store)
    start_test_session(store)
    client = _client(settings, store)
    posted = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={
            "titleType": "CertificateOfTitle",
            "titleReference": "3/SP3434",
            "clientReference": "M1O3000002R440CC4E2CAB8485E996CE86D8F0E8A35",
        },
    )
    assert posted.status_code == 200
    stop_test_session(store)
    session = store.get_session("default")
    assert session["enabled"] is False
    assert any(event.get("client_id") == "000002" for event in store.list_events("default"))
    assert any(event.get("file_name", "").endswith(".pdf") for event in store.list_events("default"))
    after_stop = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "AFTER-STOP"},
    )
    assert after_stop.status_code == 200
    assert any(event.get("client_reference") == "AFTER-STOP" for event in store.list_events("default"))
    end_test_session(store)
    assert store.list_events("default") == []
    assert store.list_reference_titles("default") == {}


def test_transaction_logs_match_mitigate_admin_format(settings, store) -> None:
    _seed_title(store)
    start_test_session(store)
    client, _token = _portal(settings, store)
    posted = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={
            "titleType": "CertificateOfTitle",
            "titleReference": "3/SP3434",
            "clientReference": "M1O3000002R440CC4E2CAB8485E996CE86D8F0E8A35",
        },
        headers={"Authorization": "ApiKey super-secret-token"},
    )
    assert posted.status_code == 200
    logs = client.get("/admin/transaction-logs")
    assert logs.status_code == 200
    assert "Title search" in logs.text
    assert "000002" in logs.text
    assert "Mitigate" in logs.text
    assert ">Test<" in logs.text
    assert "3/SP3434" in logs.text
    assert "Open call details" in logs.text
    event_id = next(
        event["event_id"]
        for event in store.list_events("default")
        if event.get("interaction") == "search"
    )
    detail = client.get(f"/admin/transaction-logs/{event_id}")
    assert detail.status_code == 200
    assert "Transaction details" in detail.text or "Title search" in detail.text
    assert "<th scope=\"col\">Field</th>" in detail.text
    assert "<th scope=\"col\">Value</th>" in detail.text
    assert "titleReference" in detail.text
    assert "body.titleReference" in detail.text or "titleReference" in detail.text
    assert "status_code" in detail.text
    assert "interaction" in detail.text
    assert "All folios" in logs.text
    assert "Apply filters" not in logs.text
    assert "Oldest first" in logs.text
    assert "tx-call-col" in logs.text
    assert "tx-status-col" in logs.text
    head = logs.text.split("<thead>", 1)[-1].split("</thead>", 1)[0]
    assert head.index("When") < head.index("Call") < head.index("Folio")
    assert head.index("Duration") < head.index("Client ID") < head.index("Company")
    assert "super-secret-token" not in detail.text
    missing = client.get("/admin/transaction-logs/not-a-real-event")
    assert missing.status_code == 404
    assert "not found" in missing.text.lower()
    order_id = posted.json()["orderId"]
    polled = client.get(f"/v3/api/national/titles/{order_id}")
    assert polled.status_code == 200
    filtered = client.get("/admin/transaction-logs", params={"folio": "NSW 3/SP3434"})
    assert filtered.status_code == 200
    assert "Title search" in filtered.text
    assert "Title search poll" in filtered.text
    assert 'name="folio"' in filtered.text
    assert "Show calls for this folio" in filtered.text
    import re

    assert re.search(r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}", filtered.text)
    oldest = client.get("/admin/transaction-logs", params={"folio": "NSW 3/SP3434", "order": "oldest"})
    assert "Oldest first" in oldest.text
    body = oldest.text.split("<tbody>", 1)[-1]
    assert body.find('tx-call-col">Title search<div') < body.find('tx-call-col">Title search poll<div')
    empty = client.get("/admin/transaction-logs", params={"folio": "QLD 1/1"})
    assert "0 matching" in empty.text
    assert empty.text.split("<tbody>", 1)[-1].count("Title search") == 0


def test_public_log_row_ignores_non_http_status() -> None:
    from api_server.transaction_logs import public_log_row

    row = public_log_row(
        {
            "event_id": "evt-1",
            "interaction": "search",
            "status": "Complete",
            "status_code": "Complete",
            "duration_ms": "12",
        }
    )
    assert row["status_code"] == 0
    assert row["ok"] is False
    assert row["duration_ms"] == 12


def test_transaction_logs_page_renders_when_log_row_has_title_status(settings, store) -> None:
    store.save_event(
        "other-run",
        {
            "event_id": "evt-title-status",
            "interaction": "search",
            "status": "Complete",
            "at": "2026-10-30T00:00:00Z",
        },
    )
    client, _token = _portal(settings, store)
    logs = client.get("/admin/transaction-logs")
    assert logs.status_code == 200
    assert "could not be rendered" not in logs.text
    panel = client.get("/admin/test")
    assert panel.status_code == 200
    assert "InfoTrack simulator" in panel.text
