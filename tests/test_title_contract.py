from api_server.contract import (
    CAPABILITY_VERSION,
    RUNTIME_SIMULATOR_MODE,
    capability,
    file_id_from_url,
    load_contract_json,
    load_manifest,
)


def test_manifest_keeps_enhanced_simulator_as_runtime() -> None:
    manifest = load_manifest()
    assert manifest["capability_version"] == CAPABILITY_VERSION
    assert manifest["runtime"]["simulator_mode"] == RUNTIME_SIMULATOR_MODE == "enhanced"
    assert load_contract_json("simulator-modes.json")["default"] == "enhanced"
    reported = capability()
    assert reported["status"] == "ok"
    assert reported["capability_version"] == "1.0.0"


def test_search_complete_file_id_differs_from_order_id() -> None:
    payload = load_contract_json("search-complete.json")
    file_id = file_id_from_url(str(payload["fileUrl"]))
    assert file_id == "2448722"
    assert file_id != str(payload["orderId"])
    assert str(payload["clientReference"]).startswith("M1O")


def test_minimal_callback_fixtures() -> None:
    order = load_contract_json("callbacks/title-order-complete.json")
    ack = load_contract_json("callbacks/title-alert-ack.json")
    change = load_contract_json("callbacks/title-alert-change.json")
    for payload in (order, ack, change):
        assert payload["orderId"]
        assert payload["orderStatus"] == "Complete"
        assert payload["clientReference"]
        assert payload["href"]
    assert ack["data"]["changes"] == []
    assert change["data"]["changes"][0]["identifier"]
