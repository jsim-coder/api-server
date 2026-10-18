from pathlib import Path

from api_server.admin_portal import _sign_session
from api_server.app import create_app
from api_server.catalogue import load_catalogue_into_store
from api_server.engine import MockEngine
from api_server.fixtures import FileStore
from api_server.openapi_load import load_specs, operations_from_specs
from api_server.settings import repo_root
from fastapi.testclient import TestClient

TEST_CAPTURES = Path(__file__).resolve().parent / "data" / "captures"


def _load(store) -> int:
    return load_catalogue_into_store(store, captures_dir=TEST_CAPTURES)


def _client(settings, store):
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    return TestClient(create_app(settings=settings, engine=MockEngine(settings, store, operations)))


def test_zero_timing_post_is_pending_and_get_completes(settings, store) -> None:
    _load(store)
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
    assert created.json()["status"] == "Pending"
    assert created.json()["data"] is None
    order_id = str(created.json()["orderId"])
    fetched = client.get(f"/v3/api/national/titles/{order_id}")
    assert fetched.json()["status"] == "Complete"
    assert fetched.json()["data"]["titleReference"] == "3/SP3434"


def test_latency_post_is_pending_until_gets_and_delay(settings, store, monkeypatch) -> None:
    _load(store)
    store.save_title_timing(20, 2)
    clock = {"now": 1_000.0}
    monkeypatch.setattr("api_server.engine.time.time", lambda: clock["now"])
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
    first = client.get(f"/v3/api/national/titles/{order_id}")
    assert first.json()["status"] == "Waiting"
    assert first.json()["data"] is None
    clock["now"] = 1_030.0
    second = client.get(f"/v3/api/national/titles/{order_id}")
    assert second.status_code == 200
    assert second.json()["status"] == "Complete"
    assert second.json()["data"]["titleReference"] == "3/SP3434"


def test_file_store_keeps_title_timing(tmp_path) -> None:
    path = tmp_path / "store.json"
    first = FileStore(path)
    first.save_title_timing(45, 3)
    first.touch_title_order("124719201", now=10.0, increment_get=True)
    second = FileStore(path)
    assert second.get_title_timing() == (45, 3)
    started, count = second.touch_title_order("124719201", now=99.0, increment_get=True)
    assert started == 10.0
    assert count == 2


def test_admin_saves_title_timing(settings, store) -> None:
    settings = settings.__class__(
        openapi_dir=settings.openapi_dir,
        store=settings.store,
        store_path=settings.store_path,
        table_name=settings.table_name,
        api_key=settings.api_key,
        aws_region=settings.aws_region,
        admin_password="portal-pass",
        admin_session_secret="portal-secret-value",
    )
    operations = operations_from_specs(load_specs(repo_root() / "openapi"))
    client = TestClient(create_app(settings=settings, engine=MockEngine(settings, store, operations)))
    token = _sign_session(settings.admin_session_secret)
    saved = client.post(
        "/admin/timing",
        data={"token": token, "delay_seconds": "25", "min_gets": "4"},
        headers={"cookie": f"api_server_admin={token}"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    assert store.get_title_timing() == (25, 4)
