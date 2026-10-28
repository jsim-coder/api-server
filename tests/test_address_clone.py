from pathlib import Path

from api_server.catalogue import load_catalogue_into_store
from api_server.engine import MockEngine
from api_server.fixtures import MemoryStore
from api_server.runtime import find_catalogue_title
from fastapi.testclient import TestClient

from api_server.app import create_app
from api_server.openapi_load import load_specs, operations_from_specs
from api_server.settings import repo_root

TEST_CAPTURES = Path(__file__).resolve().parent / "data" / "captures"


def _client(settings, store):
    load_catalogue_into_store(store, captures_dir=TEST_CAPTURES)
    store.put_provider_file("2448718", b"%PDF-1.4 clone-source", filename="2448718.pdf")
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    return TestClient(create_app(settings=settings, engine=MockEngine(settings, store, operations)))


def test_unknown_address_returns_200_and_clones_same_state_title(settings, store: MemoryStore) -> None:
    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles/address",
        params={"state": "NSW"},
        json={
            "streetNumber": {"streetNumberFrom": "99"},
            "streetName": "Unknown",
            "streetType": "Lane",
            "suburb": "Parramatta",
            "postCode": "2150",
            "clientReference": "ADDRCLONE1",
            "autoOrderPrimaryTitle": False,
            "autoOrderAssociatedTitles": False,
            "autoOrderTitleAlert": False,
        },
    )
    assert created.status_code == 200
    order_id = str(created.json()["orderId"])
    assert len(order_id) == 9
    fetched = client.get(f"/v3/api/national/titles/address/{order_id}")
    assert fetched.status_code == 200
    payload = fetched.json()
    assert payload["status"] == "Complete"
    assert payload["data"]["matchFound"] is True
    folio = payload["data"]["streetAddresses"][0]["titleReferences"][0]["titleReference"]
    assert folio.endswith("ADDRNSW")
    cloned = find_catalogue_title(store, "NSW", folio)
    assert cloned is not None
    assert cloned.data.get("folio") == folio
    assert cloned.data.get("titleReference") == folio
    assert "Parramatta" in str(cloned.data.get("address") or "")
    pdf = store.get_provider_file(cloned.order_id)
    assert pdf is not None
    assert pdf[1].startswith(b"%PDF")
    search = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={
            "titleType": "CertificateOfTitle",
            "titleReference": folio,
            "clientReference": "AFTERCLONE",
        },
    )
    assert search.status_code == 200


def test_same_unknown_address_reuses_cloned_folio(settings, store: MemoryStore) -> None:
    client = _client(settings, store)
    body = {
        "streetNumber": {"streetNumberFrom": "7"},
        "streetName": "Reuse",
        "streetType": "Road",
        "suburb": "Newtown",
        "postCode": "2042",
        "clientReference": "FIRST",
        "autoOrderPrimaryTitle": False,
    }
    first = client.post("/v3/api/national/titles/address", params={"state": "NSW"}, json=body)
    folio_one = client.get(f"/v3/api/national/titles/address/{first.json()['orderId']}").json()["data"][
        "streetAddresses"
    ][0]["titleReferences"][0]["titleReference"]
    body["clientReference"] = "SECOND"
    second = client.post("/v3/api/national/titles/address", params={"state": "NSW"}, json=body)
    folio_two = client.get(f"/v3/api/national/titles/address/{second.json()['orderId']}").json()["data"][
        "streetAddresses"
    ][0]["titleReferences"][0]["titleReference"]
    assert folio_one == folio_two


def test_cloned_folio_title_and_alert_posts_are_not_ambiguous(settings, store: MemoryStore) -> None:
    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles/address",
        params={"state": "NSW"},
        json={
            "streetNumber": {"streetNumberFrom": "12"},
            "streetName": "Clash",
            "streetType": "Street",
            "suburb": "Newtown",
            "postCode": "2042",
            "clientReference": "CLONECLASH",
            "autoOrderPrimaryTitle": False,
        },
    )
    folio = client.get(f"/v3/api/national/titles/address/{created.json()['orderId']}").json()["data"][
        "streetAddresses"
    ][0]["titleReferences"][0]["titleReference"]
    search = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": folio, "clientReference": "SEARCHCLONE"},
    )
    assert search.status_code == 200
    alert = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={
            "titleType": "CertificateOfTitle",
            "titleReference": folio,
            "clientReference": "ALERTCLONE",
            "subscriptionPeriod": "ThreeMonth",
        },
    )
    assert alert.status_code == 200
    original = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": "3/SP3434", "clientReference": "ORIGINALS"},
    )
    assert original.status_code == 200


def test_unknown_alert_clones_same_state_title(settings, store: MemoryStore) -> None:
    client = _client(settings, store)
    folio = "99/SPALERT"
    posted = client.post(
        "/v3/api/national/titles/titlealert",
        params={"state": "NSW"},
        json={
            "titleType": "CertificateOfTitle",
            "titleReference": folio,
            "clientReference": "ALERTCLONE99",
            "subscriptionPeriod": "ThreeMonth",
        },
    )
    assert posted.status_code == 200
    cloned = find_catalogue_title(store, "NSW", folio)
    assert cloned is not None
    assert cloned.data.get("folio") == folio
    assert cloned.data.get("titleReference") == folio
    fetched = client.get(f"/v3/api/national/titles/titlealert/{posted.json()['orderId']}")
    assert fetched.status_code == 200
    assert fetched.json()["data"]["titleReference"] == folio
    search = client.post(
        "/v3/api/national/titles",
        params={"state": "NSW"},
        json={"titleType": "CertificateOfTitle", "titleReference": folio, "clientReference": "AFTERALERT"},
    )
    assert search.status_code == 200


def test_reset_removes_cloned_titles_and_keeps_catalogue(settings, store: MemoryStore) -> None:
    from api_server.session import reset_test_session, start_test_session

    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles/address",
        params={"state": "NSW"},
        json={
            "streetNumber": {"streetNumberFrom": "18"},
            "streetName": "Reset",
            "streetType": "Avenue",
            "suburb": "Newtown",
            "postCode": "2042",
            "clientReference": "RESETCLONE",
            "autoOrderPrimaryTitle": False,
        },
    )
    folio = client.get(f"/v3/api/national/titles/address/{created.json()['orderId']}").json()["data"][
        "streetAddresses"
    ][0]["titleReferences"][0]["titleReference"]
    assert find_catalogue_title(store, "NSW", folio) is not None
    start_test_session(store)
    reset_test_session(store)
    assert find_catalogue_title(store, "NSW", folio) is None
    assert find_catalogue_title(store, "NSW", "3/SP3434") is not None


def test_known_address_capture_is_unchanged(settings, store: MemoryStore) -> None:
    client = _client(settings, store)
    created = client.post(
        "/v3/api/national/titles/address",
        params={"state": "nsw"},
        json={"streetName": "Good", "streetType": "Street", "suburb": "Westmead", "postCode": "2145"},
    )
    fetched = client.get(f"/v3/api/national/titles/address/{created.json()['orderId']}")
    assert fetched.json()["data"]["matchFound"] is True
