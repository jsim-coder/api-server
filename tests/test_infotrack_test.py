from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.engine import MockEngine
from api_server.fixtures import FileStore, Fixture
from api_server.openapi_load import load_specs, operations_from_specs
from api_server.session import apply_title_field_change, start_test_session, trigger_registered_alert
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
    assert webhook["changeField"] == "caveats"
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
    assert "InfoTrack Test" in home.text
    page = client.get("/admin/test")
    assert page.status_code == 200
    assert "Start test session" in page.text
    started = client.post("/admin/test", data={"token": token, "action": "start"}, follow_redirects=False)
    assert started.status_code == 303
    assert started.headers["location"].endswith("/admin/test?started=1")
    panel = client.get("/admin/test")
    assert "enabled" in panel.text
    assert "Reset to reference data" in panel.text
    assert "https://cybersensible.com/api/webhooks/infotrack_lto/v1/title/order/status" in panel.text
    assert "http://127.0.0.1:8000/api/webhooks/infotrack_lto/v1/title/order/status" in panel.text
