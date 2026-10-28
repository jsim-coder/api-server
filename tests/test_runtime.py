from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.engine import MockEngine
from api_server.fixtures import Fixture
from api_server.openapi_load import load_specs, operations_from_specs
from api_server.settings import repo_root


def _client(settings, store):
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    return TestClient(create_app(settings=settings, engine=MockEngine(settings, store, operations)))


def _seed_title(store) -> None:
    body = {
        "orderId": 2448718,
        "clientReference": "captured",
        "status": "Pending",
        "data": None,
    }
    complete = {
        "orderId": 2448718,
        "clientReference": "captured",
        "status": "Complete",
        "data": {"titleReference": "3/SP3434", "owner": "Existing owner"},
    }
    store.put(
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles",
            status=200,
            body=body,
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
            body=complete,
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
            body={"orderId": 1, "status": "Complete", "data": complete["data"]},
            query={},
            scenario="alert",
            path_params={"orderId": "1"},
        )
    )


def test_each_post_gets_a_fresh_order_and_echoes_client_reference(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    first = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "A"},
    )
    second = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "B"},
    )
    assert str(first.json()["orderId"]).isdigit()
    assert str(second.json()["orderId"]).isdigit()
    assert first.json()["orderId"] != second.json()["orderId"]
    assert first.json()["clientReference"] == "A"
    assert second.json()["clientReference"] == "B"
    fetched = client.get(f"/v3/api/national/titles/{first.json()['orderId']}")
    assert fetched.json()["clientReference"] == "A"
    assert fetched.json()["data"]["owner"] == "Existing owner"
    again = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "A"},
    )
    assert again.json()["orderId"] == first.json()["orderId"]


def test_ambiguous_title_post_still_allocates_an_order(settings, store) -> None:
    _seed_title(store)
    store.put(
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles",
            status=200,
            body={"orderId": 1, "status": "Pending", "data": None},
            query={"state": "NSW"},
            scenario="title-duplicate",
            request={"titleReference": "3/SP3434", "titleType": "CertificateOfTitle"},
        )
    )
    client = _client(settings, store)
    posted = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "DUP"},
    )
    assert posted.status_code == 200
    assert str(posted.json()["orderId"]).isdigit()
    assert posted.json()["orderId"] != 2448718


def test_compat_prefix_and_ambiguous_nested_address(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    created = client.post(
        "/service/au-api/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "prefix"},
    )
    assert created.status_code == 200
    health = client.get("/service/au-api/health")
    assert health.status_code == 200
    store.put(
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles/address",
            status=200,
            body={"ok": 1},
            query={"state": "NSW"},
            scenario="one",
            request={"streetName": "Good", "streetNumber": {"streetNumberFrom": "49"}},
        )
    )
    store.put(
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles/address",
            status=200,
            body={"ok": 2},
            query={"state": "NSW"},
            scenario="two",
            request={"streetName": "Good", "streetNumber": {"streetNumberFrom": "49"}},
        )
    )
    clash = client.post(
        "/v3/api/national/titles/address",
        params={"state": "NSW"},
        json={"streetName": "Good", "streetNumber": {"streetNumberFrom": "49"}},
    )
    assert clash.status_code == 200


def test_title_version_change_is_isolated_by_run(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    headers_a = {"x-api-server-run": "run-a"}
    headers_b = {"x-api-server-run": "run-b"}
    search_a = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        headers=headers_a,
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "A1"},
    )
    alert = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        headers=headers_a,
        json={"titleReference": "3/SP3434", "clientReference": "ALERT-A"},
    )
    search_b = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        headers=headers_b,
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "B1"},
    )
    store.put_title_version("run-a", "NSW#3/SP3434", 2, {"titleReference": "3/SP3434", "owner": "Replacement owner"})
    original = client.get(f"/v3/api/national/titles/{search_a.json()['orderId']}", headers=headers_a)
    alert_get = client.get(f"/v3/api/national/titles/titlealert/{alert.json()['orderId']}", headers=headers_a)
    other = client.get(f"/v3/api/national/titles/{search_b.json()['orderId']}", headers=headers_b)
    follow_up = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        headers=headers_a,
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "A2"},
    )
    follow_get = client.get(f"/v3/api/national/titles/{follow_up.json()['orderId']}", headers=headers_a)
    assert original.json()["data"]["owner"] == "Existing owner"
    assert alert_get.json()["data"]["titleReference"] == "3/SP3434"
    assert alert_get.json()["data"]["startDate"]
    assert alert_get.json()["data"]["endDate"]
    assert alert_get.json()["data"]["changes"] == []
    assert other.json()["data"]["owner"] == "Existing owner"
    assert follow_get.json()["data"]["owner"] == "Replacement owner"
    assert follow_up.json()["orderId"] != search_a.json()["orderId"]


def test_repeated_latency_starts_a_new_clock(settings, store, monkeypatch) -> None:
    _seed_title(store)
    store.save_title_timing(20, 1)
    clock = {"now": 1_000.0}
    monkeypatch.setattr("api_server.engine.time.time", lambda: clock["now"])
    client = _client(settings, store)
    first = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "L1"},
    )
    waiting = client.get(f"/v3/api/national/titles/{first.json()['orderId']}")
    assert waiting.json()["status"] == "Waiting"
    clock["now"] = 1_030.0
    done = client.get(f"/v3/api/national/titles/{first.json()['orderId']}")
    assert done.json()["status"] == "Complete"
    second = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "L2"},
    )
    again = client.get(f"/v3/api/national/titles/{second.json()['orderId']}")
    assert again.json()["status"] == "Waiting"


def test_titlealert_without_catalogue_source_is_not_implemented(settings, store) -> None:
    client = _client(settings, store)
    posted = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={"titleReference": "99/SP1", "clientReference": "ALERT99", "subscriptionPeriod": "SixMonth"},
    )
    assert posted.status_code == 501
    assert posted.json()["error"] == "no_fixture"


def test_titlealert_reuses_title_search_data_and_period(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    first = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={
            "titleReference": "3/SP3434",
            "clientReference": "M1O3000002R440CC4E2CAB8485E996CE86D8F0E8A35",
            "subscriptionPeriod": "SixMonth",
        },
    )
    second = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={
            "titleReference": "3/SP3434",
            "clientReference": "M1O3000002RAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
            "subscriptionPeriod": "TwelveMonth",
        },
    )
    assert str(first.json()["orderId"]).isdigit()
    assert str(second.json()["orderId"]).isdigit()
    assert first.json()["orderId"] != second.json()["orderId"]
    fetched = client.get(f"/v3/api/national/titles/titlealert/{first.json()['orderId']}")
    data = fetched.json()["data"]
    assert data["titleReference"] == "3/SP3434"
    assert data["subscriptionPeriod"] == "SixMonth"
    assert data["startDate"]
    assert data["endDate"]
    assert data["changes"] == []
    later = client.get(f"/v3/api/national/titles/titlealert/{second.json()['orderId']}")
    assert later.json()["data"]["subscriptionPeriod"] == "TwelveMonth"


def test_reset_and_latency_are_isolated_by_run(settings, store, monkeypatch) -> None:
    from api_server.session import reset_test_session, start_test_session

    _seed_title(store)
    start_test_session(store, run_id="run-a")
    start_test_session(store, run_id="run-b")
    client = _client(settings, store)
    headers_a = {"x-api-server-run": "run-a"}
    headers_b = {"x-api-server-run": "run-b"}
    search_a = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        headers=headers_a,
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "ISO-A"},
    )
    search_b = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        headers=headers_b,
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "ISO-B"},
    )
    order_a = str(search_a.json()["orderId"])
    order_b = str(search_b.json()["orderId"])
    assert store.get_order("run-a", order_a) is not None
    assert store.get_order("run-b", order_b) is not None
    reset_test_session(store, run_id="run-a")
    assert store.get_order("run-a", order_a) is None
    assert store.get_order("run-b", order_b) is not None

    store.save_title_timing(0, 0)
    store.save_title_timing(20, 1, run_id="run-b")
    clock = {"now": 1_000.0}
    monkeypatch.setattr("api_server.engine.time.time", lambda: clock["now"])
    waiting = client.get(f"/v3/api/national/titles/{order_b}", headers=headers_b)
    assert waiting.json()["status"] == "Waiting"
    search_a2 = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        headers=headers_a,
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "ISO-A2"},
    )
    ready = client.get(f"/v3/api/national/titles/{search_a2.json()['orderId']}", headers=headers_a)
    assert ready.json()["status"] == "Complete"
