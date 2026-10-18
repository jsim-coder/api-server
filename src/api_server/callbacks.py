from __future__ import annotations

import hashlib
import hmac
import ipaddress
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse

CALLBACK_TIMEOUT_SECONDS = 3.0


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def callback_url_error(url: str, *, hosted: bool, allowlist: tuple[str, ...]) -> str:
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
) -> dict[str, str | int]:
    data = payload.encode("utf-8")
    headers = {"content-type": "application/json"}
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
