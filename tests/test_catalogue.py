import base64
import json

from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.catalogue import fixtures_from_catalogue, load_catalogue_into_store
from api_server.engine import MockEngine
from api_server.fixtures import Fixture
from api_server.openapi_load import load_specs, operations_from_specs
from api_server.settings import repo_root


def test_catalogue_post_and_get_return_complete_title_data(settings, store) -> None:
    count = load_catalogue_into_store(store)
    assert count >= 20
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    client = TestClient(create_app(settings=settings, engine=MockEngine(settings, store, operations)))
    created = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={
            "titleType": "CertificateOfTitle",
            "titleReference": "12/SP88012",
            "clientReference": "ORGACME121SP88012",
        },
    )
    assert created.status_code == 200
    payload = created.json()
    assert payload["status"] == "Complete"
    assert payload["data"]["titleReference"] == "12/SP88012"
    assert payload["data"]["address"]
    order_id = str(payload["orderId"])
    fetched = client.get(f"/v3/api/national/titles/{order_id}")
    assert fetched.status_code == 200
    assert fetched.json()["data"]["landDescription"]
    assert fetched.json()["orderStatus"] == "Complete"


def test_unknown_title_is_not_invented(settings, store) -> None:
    load_catalogue_into_store(store)
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    client = TestClient(create_app(settings=settings, engine=MockEngine(settings, store, operations)))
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
    load_catalogue_into_store(store)
    fallback = store.get("POST", "/v3/api/national/titles", {}, request={"titleReference": "NO/SUCH-TITLE"})
    assert fallback is None
    hit = store.get(
        "POST",
        "/v3/api/national/titles",
        {"state": "NSW"},
        request={"titleReference": "12/SP88012", "titleType": "CertificateOfTitle", "clientReference": "ANY"},
    )
    assert hit is not None
    assert hit.body["data"]["titleReference"] == "12/SP88012"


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


def test_lambda_handler_reads_base64_body_and_query(monkeypatch, tmp_path) -> None:
    from api_server.fixtures import FileStore
    from api_server.settings import repo_root as api_root
    import api_server.handler as handler_mod

    path = tmp_path / "store.json"
    load_catalogue_into_store(FileStore(path))
    monkeypatch.setenv("API_SERVER_STORE", "file")
    monkeypatch.setenv("API_SERVER_STORE_PATH", str(path))
    monkeypatch.setenv("API_SERVER_OPENAPI_DIR", str(api_root() / "openapi"))
    handler_mod._engine = None
    payload = json.dumps(
        {
            "titleType": "CertificateOfTitle",
            "titleReference": "12/SP88012",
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
    assert body["status"] == "Complete"
    assert body["data"]["titleReference"] == "12/SP88012"
