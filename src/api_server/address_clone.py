from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from api_server.fixtures import Fixture, FixtureStore, match_sort_key
from api_server.runtime import CatalogueTitle, find_catalogue_title, source_file_id_from_body, title_key
from api_server.title_files import file_id_from_url, resolve_file_path

GET_TITLE = "/v3/api/national/titles/{orderId}"
AU_STATES = ("NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT")


@dataclass(frozen=True)
class ClonedAddressSearch:
    post: Fixture
    get: Fixture
    catalogue: CatalogueTitle


def normalised_address(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def format_address_label(request: dict[str, Any], state: str) -> str:
    number = ""
    street_number = request.get("streetNumber")
    if isinstance(street_number, dict):
        number = str(street_number.get("streetNumberFrom") or "").strip()
    unit = str(request.get("unitFlatShopNumber") or "").strip()
    name = str(request.get("streetName") or "").strip()
    kind = str(request.get("streetType") or "").strip()
    suburb = str(request.get("suburb") or "").strip()
    postcode = str(request.get("postCode") or "").strip()
    street = " ".join(part for part in (unit, number, name, kind) if part).strip()
    locality = " ".join(part for part in (suburb, state, postcode) if part).strip()
    return ", ".join(part for part in (street, locality) if part)


def list_catalogue_titles_for_state(store: FixtureStore, state: str) -> list[CatalogueTitle]:
    wanted = str(state or "").strip().upper()
    rows: list[CatalogueTitle] = []
    seen: set[str] = set()
    for fixture in store.list_for_route("GET", GET_TITLE):
        body = fixture.body if isinstance(fixture.body, dict) else {}
        data = body.get("data") if isinstance(body.get("data"), dict) else None
        if not isinstance(data, dict):
            continue
        folio = str(data.get("titleReference") or data.get("folio") or "").strip()
        found_state = str(data.get("state") or fixture.query.get("state") or "").strip().upper()
        if wanted and found_state != wanted:
            continue
        order_id = str(fixture.path_params.get("orderId") or body.get("orderId") or "").strip()
        if not folio or not order_id:
            continue
        key = title_key(found_state, folio)
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            CatalogueTitle(order_id=order_id, state=found_state or wanted, folio=folio, data=data, fixture=fixture)
        )
    return rows


def find_catalogue_title_by_address(store: FixtureStore, state: str, label: str) -> CatalogueTitle | None:
    wanted = normalised_address(label)
    if not wanted:
        return None
    for row in list_catalogue_titles_for_state(store, state):
        nested = row.data.get("address")
        text = nested if isinstance(nested, str) else ""
        if isinstance(nested, dict):
            text = " ".join(str(nested.get(key) or "") for key in ("addressLine1", "suburb", "state", "postcode", "postCode"))
        if normalised_address(text) == wanted or wanted in normalised_address(text):
            return row
    return None


def _rewrite_address(data: dict[str, Any], label: str, state: str, request: dict[str, Any]) -> None:
    nested = data.get("address")
    suburb = str(request.get("suburb") or "").strip()
    postcode = str(request.get("postCode") or "").strip()
    if isinstance(nested, dict):
        nested["addressLine1"] = label.split(",")[0].strip() or str(nested.get("addressLine1") or "")
        if suburb:
            nested["suburb"] = suburb
        nested["state"] = state
        if postcode:
            nested["postcode"] = postcode
            nested["postCode"] = postcode
        return
    data["address"] = label


def _copy_pdf(store: FixtureStore, source: CatalogueTitle, dest_id: str, files_dir: Path) -> str:
    tokens = [source_file_id_from_body(source.fixture.body), source.order_id, dest_id]
    content = b""
    filename = f"{dest_id}.pdf"
    for token in tokens:
        mapped = str(token or "").strip()
        if not mapped:
            continue
        found = store.get_provider_file(mapped)
        if found is not None:
            filename, content = found
            break
        path = resolve_file_path(files_dir, mapped)
        if path is not None and path.is_file():
            filename, content = path.name, path.read_bytes()
            break
    if not content:
        return ""
    file_id = file_id_from_url(dest_id) or dest_id
    store.put_provider_file(file_id, content, filename=filename, aliases=(dest_id, source.order_id))
    return file_id


def _apply_cloned_identity(
    data: dict[str, Any],
    *,
    folio: str,
    state: str,
    label: str,
    request: dict[str, Any],
) -> None:
    data["titleReference"] = folio
    data["folio"] = folio
    data["state"] = state
    has_street = any(str(request.get(key) or "").strip() for key in ("streetName", "suburb", "postCode", "unitFlatShopNumber"))
    if isinstance(request.get("streetNumber"), dict) and str(request["streetNumber"].get("streetNumberFrom") or "").strip():
        has_street = True
    if has_street:
        _rewrite_address(data, label, state, request)


def is_cloned_title_fixture(fixture: Fixture) -> bool:
    return str(fixture.scenario or "").startswith("clone-")


def purge_cloned_titles(store: FixtureStore) -> int:
    removed = 0
    for fixture in list(store.list_for_route("GET", GET_TITLE)):
        if not is_cloned_title_fixture(fixture):
            continue
        store.delete(
            "GET",
            GET_TITLE,
            match_sort_key(fixture.path_params, fixture.query, fixture.request, fixture.scenario),
        )
        removed += 1
    return removed


def materialise_unknown_title(
    store: FixtureStore,
    *,
    run_id: str,
    state: str,
    folio: str,
    files_dir: Path,
    request: dict[str, Any] | None = None,
    label: str = "",
) -> CatalogueTitle | None:
    wanted_state = str(state or "").strip().upper()
    wanted_folio = str(folio or "").strip()
    if wanted_state not in AU_STATES or not wanted_folio:
        return None
    existing = find_catalogue_title(store, wanted_state, wanted_folio)
    if existing is not None:
        return existing
    pool = list_catalogue_titles_for_state(store, wanted_state) or list_catalogue_titles_for_state(store, "")
    if not pool:
        return None
    payload = dict(request or {})
    source = pool[abs(hash(f"{wanted_state}:{wanted_folio}")) % len(pool)]
    dest_id = store.allocate_order_id(run_id)
    cloned = persist_cloned_title(
        store,
        source=source,
        state=wanted_state,
        folio=wanted_folio,
        order_id=dest_id,
        label=label or wanted_folio,
        request=payload,
        files_dir=files_dir,
    )
    store.put_title_version(run_id, title_key(wanted_state, wanted_folio), 1, copy.deepcopy(cloned.data))
    return cloned


def persist_cloned_title(
    store: FixtureStore,
    *,
    source: CatalogueTitle,
    state: str,
    folio: str,
    order_id: str,
    label: str,
    request: dict[str, Any],
    files_dir: Path,
) -> CatalogueTitle:
    data = copy.deepcopy(source.data)
    _apply_cloned_identity(data, folio=folio, state=state, label=label, request=request)
    file_id = _copy_pdf(store, source, order_id, files_dir)
    body = copy.deepcopy(source.fixture.body if isinstance(source.fixture.body, dict) else {})
    body["orderId"] = int(order_id) if str(order_id).isdigit() else order_id
    body["status"] = "Complete"
    body["statusMessage"] = "Complete"
    body["displayStatus"] = "Complete"
    body["orderStatus"] = "Complete"
    body["data"] = data
    if file_id:
        body["fileUrl"] = f"/v3/api/files/{file_id}"
    get_fixture = Fixture(
        method="GET",
        path_template=GET_TITLE,
        status=200,
        body=body,
        query={},
        scenario=f"clone-{folio}",
        path_params={"orderId": str(order_id)},
    )
    store.put(get_fixture)
    cloned = CatalogueTitle(order_id=str(order_id), state=state, folio=folio, data=data, fixture=get_fixture)
    return cloned


def materialise_address_search(
    store: FixtureStore,
    *,
    run_id: str,
    query: dict[str, str],
    request: dict[str, Any],
    files_dir: Path,
) -> ClonedAddressSearch:
    state = str(query.get("state") or request.get("state") or "NSW").strip().upper()
    if state not in AU_STATES:
        state = "NSW"
    label = format_address_label(request, state)
    existing = find_catalogue_title_by_address(store, state, label)
    if existing is None:
        pool = list_catalogue_titles_for_state(store, state) or list_catalogue_titles_for_state(store, "")
        if not pool:
            empty_get = Fixture(
                method="GET",
                path_template="/v3/api/national/titles/address/{orderId}",
                status=200,
                body={
                    "status": "Complete",
                    "statusMessage": "Complete",
                    "displayStatus": "Complete",
                    "data": {"matchFound": False, "streetAddresses": []},
                },
                query={},
                scenario="address-empty",
            )
            empty_post = Fixture(
                method="POST",
                path_template="/v3/api/national/titles/address",
                status=200,
                body={"status": "Pending", "clientReference": str(request.get("clientReference") or "")},
                query=query,
                scenario="address-empty",
            )
            return ClonedAddressSearch(post=empty_post, get=empty_get, catalogue=CatalogueTitle("", state, "", {}, empty_get))
        source = pool[abs(hash(f"{state}:{label}")) % len(pool)]
        dest_id = store.allocate_order_id(run_id)
        folio = f"{int(dest_id[-4:] or 1)}/ADDR{state}"
        while find_catalogue_title(store, state, folio) is not None:
            dest_id = store.allocate_order_id(run_id)
            folio = f"{int(dest_id[-4:] or 1)}/ADDR{state}"
        existing = persist_cloned_title(
            store,
            source=source,
            state=state,
            folio=folio,
            order_id=dest_id,
            label=label,
            request=request,
            files_dir=files_dir,
        )
        store.put_title_version(run_id, title_key(state, folio), 1, copy.deepcopy(existing.data))
    get = Fixture(
        method="GET",
        path_template="/v3/api/national/titles/address/{orderId}",
        status=200,
        body={
            "status": "Complete",
            "statusMessage": "Complete",
            "displayStatus": "Complete",
            "clientReference": str(request.get("clientReference") or ""),
            "data": {
                "matchFound": True,
                "streetAddresses": [
                    {
                        "address": label,
                        "titleReferences": [
                            {
                                "titleReference": existing.folio,
                                "status": "Complete",
                                "statusMessage": "Search only",
                                "orderId": None,
                            }
                        ],
                    }
                ],
            },
        },
        query={},
        scenario="address-clone",
    )
    post = Fixture(
        method="POST",
        path_template="/v3/api/national/titles/address",
        status=200,
        body={"status": "Pending", "clientReference": str(request.get("clientReference") or "")},
        query=query,
        scenario="address-clone",
    )
    return ClonedAddressSearch(post=post, get=get, catalogue=existing)
