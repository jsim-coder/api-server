from api_server.callbacks import (
    INFO_TRACK_SIGNATURE_HEADER,
    TITLEALERT_CALLBACK_PATH,
    TITLE_CALLBACK_PATH,
    callback_url_error,
    post_callback,
    register_callback_addresses,
    sign_infotrack_body,
    sign_mitigate_body,
    title_alert_notification,
    title_order_notification,
)
from api_server.runtime import RUN_HEADER
from api_server.fixtures import FileStore, MemoryStore


def test_local_mode_allows_loopback() -> None:
    assert callback_url_error("http://127.0.0.1:8000/hook", hosted=False, allowlist=()) == ""


def test_hosted_mode_requires_https_allowlist() -> None:
    assert "HTTPS" in callback_url_error("http://example.test/hook", hosted=True, allowlist=("example.test",))
    assert "ALLOWLIST" in callback_url_error("https://example.test/hook", hosted=True, allowlist=())
    assert "not on the hosted allow-list" in callback_url_error(
        "https://other.test/hook", hosted=True, allowlist=("example.test",)
    )
    assert callback_url_error("https://example.test/hook", hosted=True, allowlist=("example.test",)) in {
        "",
        "That callback URL resolves to a private address.",
    }


def test_infotrack_signature_is_hex_without_prefix() -> None:
    digest = sign_infotrack_body(b'{"orderId":"1"}', "secret")
    assert digest == sign_mitigate_body(b'{"orderId":"1"}', "secret")
    assert "=" not in digest
    assert len(digest) == 64


def test_title_and_titlealert_notifications_use_infotrack_paths() -> None:
    title = title_order_notification(
        order_id="307123",
        client_reference="REF1",
        state="NSW",
        folio="3/SP3434",
        test_run_id="run-acme",
    )
    assert title["orderStatus"] == "Complete"
    assert title["testRunId"] == "run-acme"
    assert title["href"].endswith("/v3/api/national/titles/307123")
    alert = title_alert_notification(
        order_id="307201",
        client_reference="REF1",
        state="NSW",
        folio="3/SP3434",
        changes=[{"description": "Mortgage", "identifier": "AM1"}],
    )
    assert "/titlealert/307201" in alert["href"]
    assert "data" not in alert
    assert TITLE_CALLBACK_PATH == "/v1/title/order/status"
    assert TITLEALERT_CALLBACK_PATH == TITLE_CALLBACK_PATH


def test_registered_webhooks_share_order_completed_url() -> None:
    store = MemoryStore()
    register_callback_addresses(
        store,
        title_url="http://127.0.0.1:8000/api/webhooks/v1/title/order/status",
        titlealert_url="http://127.0.0.1:8000/api/webhooks/v1/title/alert/status",
    )
    registered = store.get_registered_webhooks()
    assert registered["title"].endswith("/v1/title/order/status")
    assert registered["titlealert"] == registered["title"]
    assert store.get_webhook()[0] == registered["title"]


def test_post_callback_sends_run_header(monkeypatch) -> None:
    captured: dict[str, str] = {}

    class Done(Exception):
        pass

    def fake_open(request, timeout=0):  # noqa: ARG001
        captured.update({key.lower(): value for key, value in request.header_items()})
        raise Done()

    monkeypatch.setattr("api_server.callbacks.urllib.request.build_opener", lambda *_a, **_k: type("O", (), {"open": staticmethod(fake_open)})())
    try:
        post_callback("http://127.0.0.1:9/hook", "{}", secret="secret", run_id="run-acme")
    except Done:
        pass
    assert captured.get(RUN_HEADER) == "run-acme"
    assert captured.get(INFO_TRACK_SIGNATURE_HEADER.lower()) == sign_infotrack_body(b"{}", "secret")


def test_file_store_persists_registered_webhook_pair(tmp_path) -> None:
    path = tmp_path / "store.json"
    store = FileStore(path)
    store.save_registered_webhooks(title_url="http://127.0.0.1:8000/title", titlealert_url="http://127.0.0.1:8000/alert")
    reloaded = FileStore(path)
    registered = reloaded.get_registered_webhooks()
    assert registered["title"] == "http://127.0.0.1:8000/title"
    assert registered["titlealert"] == "http://127.0.0.1:8000/alert"
