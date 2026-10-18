from api_server.callbacks import callback_url_error, sign_mitigate_body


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


def test_mitigate_signature_is_sha256_hex() -> None:
    assert sign_mitigate_body(b'{"orderId":"1"}', "secret").startswith("sha256=")
