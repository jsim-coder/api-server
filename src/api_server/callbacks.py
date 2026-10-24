from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import socket
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from api_server.runtime import RUN_HEADER

CALLBACK_TIMEOUT_SECONDS = 3.0
TITLE_KIND = "title"
TITLEALERT_KIND = "titlealert"
TITLE_CALLBACK_PATH = "/v1/title/order/status"
TITLEALERT_CALLBACK_PATH = "/v1/title/alert/status"
INFO_TRACK_HREF_HOST = "https://stagesearch.infotrack.com.au/service/au-api"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def callback_url_error(url: str, *, hosted: bool, allowlist: tuple[str, ...]) -> str:
    if not str(url or "").strip():
        return "A callback URL is required."
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        return "The callback URL must start with http:// or https://."
    if host in {"169.254.169.254", "metadata.google.internal"}:
        return "That callback URL is not allowed."
    if hosted:
        if parsed.scheme != "https":
            return "Hosted callbacks must use HTTPS."
        if not allowlist:
            return "Set API_SERVER_WEBHOOK_ALLOWLIST before sending hosted callbacks."
        if host not in allowlist:
            return "That callback host is not on the hosted allow-list."
        if _resolves_to_private(host):
            return "That callback URL resolves to a private address."
        return ""
    return ""


def _resolves_to_private(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return True
    for info in infos:
        address = info[4][0]
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            continue
        if parsed.is_private or parsed.is_loopback or parsed.is_link_local or parsed.is_multicast:
            return True
    return False


def sign_mitigate_body(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def post_callback(
    url: str,
    payload: str,
    *,
    secret: str = "",
    timeout: float = CALLBACK_TIMEOUT_SECONDS,
    run_id: str = "",
) -> dict[str, str | int]:
    data = payload.encode("utf-8")
    headers = {"content-type": "application/json"}
    run = str(run_id or "").strip()
    if run:
        headers[RUN_HEADER] = run
    if secret:
        headers["x-mitigate-signature"] = sign_mitigate_body(data, secret)
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read(800)
            return {
                "status": int(response.status),
                "excerpt": raw.decode("utf-8", errors="replace"),
                "outcome": "delivered" if 200 <= int(response.status) < 300 else "rejected",
            }
    except urllib.error.HTTPError as exc:
        raw = exc.read(800)
        return {
            "status": int(exc.code),
            "excerpt": raw.decode("utf-8", errors="replace"),
            "outcome": "rejected",
        }
    except TimeoutError:
        return {"status": 0, "excerpt": "", "outcome": "uncertain"}
    except OSError:
        return {"status": 0, "excerpt": "", "outcome": "not_sent"}


def title_order_notification(
    *,
    order_id: str,
    client_reference: str = "",
    state: str = "",
    folio: str = "",
    status: str = "Complete",
    href: str = "",
    test_run_id: str = "",
) -> dict[str, Any]:
    order = str(order_id or "").strip()
    host = INFO_TRACK_HREF_HOST
    payload = {
        "orderId": order,
        "orderStatus": status,
        "displayStatus": "" if status == "Complete" else status,
        "failureReason": "",
        "clientReference": client_reference,
        "statusDate": datetime.now().strftime("%d/%m/%Y"),
        "href": href or f"{host}/v3/api/national/titles/{order}",
        "titleOrders": [],
        "documentOrders": [],
        "state": state,
        "titleReference": folio,
    }
    run = str(test_run_id or "").strip()
    if run:
        payload["testRunId"] = run
    return payload


def title_alert_notification(
    *,
    order_id: str,
    client_reference: str = "",
    state: str = "",
    folio: str = "",
    status: str = "Complete",
    start_date: str = "",
    end_date: str = "",
    changes: list[dict[str, Any]] | None = None,
    href: str = "",
    test_run_id: str = "",
) -> dict[str, Any]:
    order = str(order_id or "").strip()
    host = INFO_TRACK_HREF_HOST
    stamp = datetime.now().strftime("%d/%m/%Y")
    payload = title_order_notification(
        order_id=order,
        client_reference=client_reference,
        state=state,
        folio=folio,
        status=status,
        href=href or f"{host}/v3/api/national/titles/titlealert/{order}",
        test_run_id=test_run_id,
    )
    payload["data"] = {
        "titleReference": folio,
        "startDate": start_date or stamp,
        "endDate": end_date or stamp,
        "changes": list(changes or []),
    }
    payload["status"] = status
    payload["statusMessage"] = status
    return payload


def dumps_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2)


def callback_url_for(store: Any, kind: str) -> str:
    registered = store.get_registered_webhooks() if hasattr(store, "get_registered_webhooks") else {}
    if kind == TITLEALERT_KIND:
        return str(registered.get("titlealert") or "").strip()
    return str(registered.get("title") or "").strip()


def register_callback_addresses(
    store: Any,
    *,
    title_url: str | None = None,
    titlealert_url: str | None = None,
) -> dict[str, str]:
    store.save_registered_webhooks(title_url=title_url, titlealert_url=titlealert_url)
    return store.get_registered_webhooks()


def send_title_callback(
    url: str, payload: dict[str, Any] | str, *, secret: str = "", run_id: str = ""
) -> dict[str, str | int]:
    body = payload if isinstance(payload, str) else dumps_payload(payload)
    return post_callback(url, body, secret=secret, run_id=run_id)


def send_titlealert_callback(
    url: str, payload: dict[str, Any] | str, *, secret: str = "", run_id: str = ""
) -> dict[str, str | int]:
    return send_title_callback(url, payload, secret=secret, run_id=run_id)
