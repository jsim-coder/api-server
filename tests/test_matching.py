from api_server.fixtures import Fixture, MemoryStore, match_sort_key
from api_server.matching import AmbiguousMatch, nested_satisfies, select_fixture


def test_nested_street_number_is_kept_for_matching() -> None:
    expected = {"streetName": "Good", "streetNumber": {"streetNumberFrom": "49", "streetNumberTo": "51"}}
    matching = {"streetName": "Good", "streetNumber": {"streetNumberFrom": "49", "streetNumberTo": "51"}}
    wrong = {"streetName": "Good", "streetNumber": {"streetNumberFrom": "1", "streetNumberTo": "2"}}
    name_only = {"streetName": "Good"}
    assert nested_satisfies(expected, matching)
    assert not nested_satisfies(expected, wrong)
    assert nested_satisfies(name_only, matching)
    left = match_sort_key({}, {}, expected)
    right = match_sort_key({}, {}, wrong)
    assert left != right
    assert "streetNumberFrom" in left


def test_client_reference_is_ignored_but_nested_fields_are_not() -> None:
    store = MemoryStore()
    store.put(
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles/address",
            status=200,
            body={"ok": True},
            query={"state": "NSW"},
            scenario="good-street",
            request={"streetName": "Good", "streetNumber": {"streetNumberFrom": "49"}},
        )
    )
    hit = store.get(
        "POST",
        "/v3/api/national/titles/address",
        {"state": "NSW"},
        request={
            "streetName": "Good",
            "streetNumber": {"streetNumberFrom": "49"},
            "clientReference": "other-company",
        },
    )
    miss = store.get(
        "POST",
        "/v3/api/national/titles/address",
        {"state": "NSW"},
        request={"streetName": "Good", "streetNumber": {"streetNumberFrom": "99"}},
    )
    assert hit is not None
    assert miss is None


def test_equally_specific_fixtures_are_ambiguous() -> None:
    rows = [
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles",
            status=200,
            body={"a": 1},
            query={"state": "NSW"},
            scenario="one",
            request={"titleReference": "3/SP3434"},
        ),
        Fixture(
            method="POST",
            path_template="/v3/api/national/titles",
            status=200,
            body={"a": 2},
            query={"state": "NSW"},
            scenario="two",
            request={"titleReference": "3/SP3434"},
        ),
    ]
    try:
        select_fixture(rows, {}, {"state": "NSW"}, {"titleReference": "3/SP3434"})
    except AmbiguousMatch:
        return
    raise AssertionError("expected AmbiguousMatch")
