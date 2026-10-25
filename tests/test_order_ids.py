from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.engine import MockEngine
from api_server.fixtures import FileStore, Fixture
from api_server.openapi_load import load_specs, operations_from_specs
from api_server.runtime import SimulatedOrder
from api_server.session import start_test_session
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
            body={
                "orderId": 2448718,
                "clientReference": "captured",
                "status": "Complete",
                "fileUrl": "https://example.test/v3/api/files/2448722",
                "data": data,
            },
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


def test_concurrent_creation_allocates_unique_numeric_ids(settings, store) -> None:
    _seed_title(store)
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    engine = MockEngine(settings, store, operations)

    def create(index: int):
        return engine.dispatch(
            "POST",
            "/v3/api/national/titles",
            query={"state": "NSW"},
            body={
                "titleType": "CertificateOfTitle",
                "titleReference": "3/SP3434",
                "clientReference": f"CONCUR-{index}",
            },
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(create, range(8)))
    ids = [str(row.body["orderId"]) for row in responses]
    assert all(row.status == 200 for row in responses)
    assert all(token.isdigit() and len(token) == 9 for token in ids)
    assert len(set(ids)) == 8
    assert "2448718" not in ids
    assert not any(token.endswith("2448718") and token != "2448718" for token in ids)


def test_repeat_client_reference_keeps_issued_order(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    first = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "SAME-REF"},
    )
    second = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "SAME-REF"},
    )
    alert_first = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={"titleReference": "3/SP3434", "clientReference": "SAME-REF", "subscriptionPeriod": "SixMonth"},
    )
    alert_second = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={"titleReference": "3/SP3434", "clientReference": "SAME-REF", "subscriptionPeriod": "SixMonth"},
    )
    assert first.json()["orderId"] == second.json()["orderId"]
    assert alert_first.json()["orderId"] == alert_second.json()["orderId"]
    assert str(first.json()["orderId"]) != str(alert_first.json()["orderId"])


def test_cross_run_orders_are_isolated(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        headers={"x-api-server-run": "run-a"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "RUN-A"},
    )
    order_id = created.json()["orderId"]
    same = client.get(f"/v3/api/national/titles/{order_id}", headers={"x-api-server-run": "run-a"})
    other = client.get(f"/v3/api/national/titles/{order_id}", headers={"x-api-server-run": "run-b"})
    assert same.status_code == 200
    assert same.json()["data"]["owner"] == "Existing owner"
    assert other.status_code == 501


def test_get_rejects_wrong_order_type(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    search = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "TYPE-1"},
    )
    alert = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={"titleReference": "3/SP3434", "clientReference": "TYPE-1", "subscriptionPeriod": "ThreeMonth"},
    )
    search_id = search.json()["orderId"]
    alert_id = alert.json()["orderId"]
    assert client.get(f"/v3/api/national/titles/{search_id}").status_code == 200
    assert client.get(f"/v3/api/national/titles/titlealert/{alert_id}").status_code == 200
    assert client.get(f"/v3/api/national/titles/titlealert/{search_id}").status_code == 404
    assert client.get(f"/v3/api/national/titles/{alert_id}").status_code == 404


def test_completed_snapshots_are_preserved(settings, store) -> None:
    _seed_title(store)
    start_test_session(store)
    client = _client(settings, store)
    search = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "SNAP-1"},
    )
    alert = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={"titleReference": "3/SP3434", "clientReference": "SNAP-1", "subscriptionPeriod": "SixMonth"},
    )
    search_id = search.json()["orderId"]
    alert_id = alert.json()["orderId"]
    original = client.get(f"/v3/api/national/titles/{search_id}").json()
    store.put_title_version("default", "NSW#3/SP3434", 2, {**original["data"], "owner": "Later owner"})
    frozen_search = client.get(f"/v3/api/national/titles/{search_id}").json()
    frozen_alert = client.get(f"/v3/api/national/titles/titlealert/{alert_id}").json()
    assert frozen_search["data"]["owner"] == "Existing owner"
    assert frozen_alert["data"]["changes"] == []


def test_exact_pdf_resolution_uses_source_file_mapping(settings, store) -> None:
    _seed_title(store)
    pdf = b"%PDF-1.4 exact-source"
    store.put_provider_file("2448722", pdf, filename="2448722.pdf")
    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "PDF-1"},
    )
    order_id = str(created.json()["orderId"])
    complete = client.get(f"/v3/api/national/titles/{order_id}").json()
    assert complete["fileUrl"] == "https://example.test/v3/api/files/2448722"
    source = client.get("/v3/api/files/2448722")
    mapped = client.get(f"/v3/api/files/{order_id}")
    prefixed = client.get("/v3/api/files/22448718")
    assert source.status_code == 200
    assert source.content == pdf
    assert mapped.status_code == 200
    assert mapped.content == pdf
    assert prefixed.status_code == 404


def test_issued_order_ids_are_nine_digits_and_keep_catalogue_source(settings, store) -> None:
    _seed_title(store)
    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "NINE-1"},
    )
    order_id = str(created.json()["orderId"])
    assert order_id.isdigit()
    assert len(order_id) == 9
    assert int(order_id) >= 100_000_001
    assert order_id != "2448718"
    fetched = client.get(f"/v3/api/national/titles/{order_id}")
    assert fetched.status_code == 200
    assert str(fetched.json()["orderId"]) == order_id
    stored = store.get_order("default", order_id)
    assert stored is not None
    assert stored.source_order_id == "2448718"


def test_allocated_ids_skip_catalogue_infotrack_numbers(settings, store) -> None:
    _seed_title(store)
    store.put(
        Fixture(
            method="GET",
            path_template="/v3/api/national/titles/{orderId}",
            status=200,
            body={"orderId": 100000001, "status": "Complete", "data": {"state": "NSW", "titleReference": "9/SKIP"}},
            query={},
            scenario="reserved",
            path_params={"orderId": "100000001"},
        )
    )
    token = store.allocate_order_id("default")
    assert token == "100000002"
    assert token != "100000001"


def test_file_store_persists_order_counter(tmp_path) -> None:
    path = tmp_path / "store.json"
    first = FileStore(path)
    first.save_order(
        SimulatedOrder(
            order_id=first.allocate_order_id("default"),
            run_id="default",
            kind="search",
            path_template="/v3/api/national/titles",
            get_template="/v3/api/national/titles/{orderId}",
            scenario="persist",
            title_key="NSW#1",
            client_reference="A",
            pinned_version=1,
            post_body={},
            get_body={},
            source_order_id="2448718",
            source_file_id="2448722",
        )
    )
    second = FileStore(path)
    assert second.allocate_order_id("default") == "100000002"


def test_dynamo_order_counter_escapes_reserved_last_attribute() -> None:
    import inspect

    from api_server.fixtures import DynamoStore

    source = inspect.getsource(DynamoStore.allocate_order_id)
    assert "ExpressionAttributeNames" in source
    assert '"#last"' in source or "'#last'" in source
