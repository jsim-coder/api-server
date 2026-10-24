import base64
import json
from pathlib import Path

from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.catalogue import fixtures_from_catalogue, load_catalogue_into_store
from api_server.engine import MockEngine
from api_server.fixtures import Fixture
from api_server.openapi_load import load_specs, operations_from_specs
from api_server.settings import repo_root

TEST_CAPTURES = Path(__file__).resolve().parent / "data" / "captures"


def _load(store) -> int:
    return load_catalogue_into_store(store, captures_dir=TEST_CAPTURES)


def _client(settings, store):
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    return TestClient(create_app(settings=settings, engine=MockEngine(settings, store, operations)))


def test_capture_post_is_pending_and_get_returns_complete_data(settings, store) -> None:
    count = _load(store)
    assert count == 4
    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={
            "titleType": "CertificateOfTitle",
            "titleReference": "3/SP3434",
            "clientReference": "ORGACME3SP3434",
        },
    )
    assert created.status_code == 200
    payload = created.json()
    assert payload["status"] == "Pending"
    assert payload["data"] is None
    order_id = str(payload["orderId"])
    fetched = client.get(f"/v3/api/national/titles/{order_id}")
    assert fetched.status_code == 200
    assert fetched.json()["data"]["landDescription"]
    assert fetched.json()["status"] == "Complete"


def test_unknown_title_is_not_invented(settings, store) -> None:
    _load(store)
    client = _client(settings, store)
    missing = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={
            "titleType": "CertificateOfTitle",
            "titleReference": "NO/SUCH-TITLE",
            "clientReference": "X",
        },
    )
    assert missing.status_code == 501
    unknown_get = client.get("/v3/api/national/titles/0")
    assert unknown_get.status_code == 501


def test_catalogue_replaces_csv_fallback_for_national_titles(store) -> None:
    store.put(
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles",
            status=200,
            body={"status": "Error", "orderId": 0},
            query={},
            scenario="default",
        )
    )
    _load(store)
    fallback = store.get("POST", "/v3/api/national/titles", {}, request={"titleReference": "NO/SUCH-TITLE"})
    assert fallback is None
    hit = store.get(
        "POST",
        "/v3/api/national/titles",
        {"state": "NSW"},
        request={"titleReference": "3/SP3434", "titleType": "CertificateOfTitle", "clientReference": "ANY"},
    )
    assert hit is not None
    assert hit.body["status"] == "Pending"
    complete = store.get("GET", "/v3/api/national/titles/{orderId}", {}, path_params={"orderId": "2448718"})
    assert complete is not None
    assert complete.body["data"]["titleReference"] == "3/SP3434"


def test_address_capture_matches_street_fields(settings, store) -> None:
    _load(store)
    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles/address",
        params={"state": "nsw"},
        json={"streetName": "Good", "streetType": "Street", "suburb": "Westmead", "postCode": "2145"},
    )
    assert created.status_code == 200
    assert created.json()["status"] == "Pending"
    order_id = str(created.json()["orderId"])
    fetched = client.get(f"/v3/api/national/titles/address/{order_id}")
    assert fetched.json()["data"]["matchFound"] is True


def test_fixtures_from_catalogue_are_immutable_copies() -> None:
    rows = fixtures_from_catalogue(
        {
            "titles": [
                {
                    "id": "sample-01",
                    "state": "NSW",
                    "folio_reference": "12/SP88012",
                    "title_type": "CertificateOfTitle",
                    "client_reference": "MITIGATE01",
                    "alert_period_months": 0,
                    "order_id": 124719201,
                    "search": {"data": {"titleReference": "12/SP88012", "address": "Sydney"}},
                }
            ]
        }
    )
    assert len(rows) == 2
    assert rows[0].request == {"titleReference": "12/SP88012", "titleType": "CertificateOfTitle"}
    assert "clientReference" not in rows[0].request
    search = {"data": {"titleReference": "12/SP88012", "address": "Sydney"}}
    rows = fixtures_from_catalogue(
        {
            "titles": [
                {
                    "id": "sample-01",
                    "state": "NSW",
                    "folio_reference": "12/SP88012",
                    "title_type": "CertificateOfTitle",
                    "client_reference": "MITIGATE01",
                    "alert_period_months": 0,
                    "order_id": 124719201,
                    "search": search,
                }
            ]
        }
    )
    rows[0].body["data"]["titleReference"] = "mutated"
    assert search["data"]["titleReference"] == "12/SP88012"


def test_lambda_handler_reads_base64_body_and_query(monkeypatch, tmp_path) -> None:
    from api_server.fixtures import FileStore
    from api_server.settings import repo_root as api_root
    import api_server.handler as handler_mod

    path = tmp_path / "store.json"
    load_catalogue_into_store(FileStore(path), captures_dir=TEST_CAPTURES)
    monkeypatch.setenv("API_SERVER_STORE", "file")
    monkeypatch.setenv("API_SERVER_STORE_PATH", str(path))
    monkeypatch.setenv("API_SERVER_OPENAPI_DIR", str(api_root() / "openapi"))
    handler_mod._engine = None
    payload = json.dumps(
        {
            "titleType": "CertificateOfTitle",
            "titleReference": "3/SP3434",
            "clientReference": "ORGTEST",
        }
    ).encode()
    result = handler_mod.handler(
        {
            "rawPath": "/v3/api/national/titles",
            "rawQueryString": "state=NSW",
            "queryStringParameters": None,
            "isBase64Encoded": True,
            "body": base64.b64encode(payload).decode("ascii"),
            "requestContext": {"http": {"method": "POST"}},
            "headers": {},
        },
        None,
    )
    handler_mod._engine = None
    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["status"] == "Pending"
    assert body["clientReference"] == "ORGTEST"
    assert str(body["orderId"]).isdigit()
    assert str(body["orderId"]) != "2448718"
