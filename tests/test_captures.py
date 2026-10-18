from api_server.captures import _fixtures_from_capture, _http_status


def test_failed_post_without_order_id_is_still_imported() -> None:
    rows = _fixtures_from_capture(
        {
            "case": {"id": "fail-post", "state": "nsw", "path": "/v3/api/national/titles"},
            "exchanges": [
                {
                    "method": "POST",
                    "path": "/v3/api/national/titles",
                    "query": {"state": "nsw"},
                    "request_body": {"titleReference": "9/FAIL"},
                    "http_status": 400,
                    "response_body": {"error": "bad request"},
                }
            ],
        },
        "fail-post",
    )
    assert len(rows) == 1
    assert rows[0].status == 400
    assert rows[0].path_params == {}


def test_transport_status_zero_becomes_bad_gateway() -> None:
    assert _http_status({"http_status": 0}) == 502
    assert _http_status({"http_status": 503}) == 503
