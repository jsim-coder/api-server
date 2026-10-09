from __future__ import annotations

import hashlib
import hmac
import html
import json
import time
from email import message_from_bytes
from email.policy import default
from typing import Any
from urllib.parse import parse_qs, urlencode

from api_server.csv_templates import fixtures_from_csv
from api_server.engine import MockEngine, MockResponse
from api_server.fixtures import Fixture, _tokens, match_sort_key, route_key
from api_server.openapi_load import Operation

COOKIE_NAME = "api_server_admin"
SESSION_SECONDS = 12 * 60 * 60
MAX_BODY_BYTES = 1_000_000

HTML_HEADERS = {
    "content-type": "text/html; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
}

PAGE_STYLE = """
body { margin: 0; font-family: "Segoe UI", sans-serif; color: #1c2430; background: #f4f6f8; }
header, main { width: min(1400px, calc(100% - 2rem)); margin: 0 auto; }
header { display: flex; justify-content: space-between; align-items: center; padding: 1.25rem 0; }
h1 { font-size: 1.4rem; margin: 0 0 0.5rem; }
h2 { font-size: 1.05rem; margin: 1.25rem 0 0.4rem; }
p { line-height: 1.45; }
a { color: #0b5cab; }
table { width: 100%; border-collapse: collapse; background: #fff; }
th, td { border-bottom: 1px solid #d5dbe3; text-align: left; vertical-align: top; padding: 0.6rem; }
th { font-size: 0.85rem; }
.wrap { overflow-x: auto; }
.card { background: #fff; border: 1px solid #d5dbe3; padding: 1rem; margin: 1rem 0; }
label { display: block; font-size: 0.85rem; margin: 0.6rem 0 0.2rem; }
input[type="text"], input[type="password"], input[type="number"], textarea { width: 100%; box-sizing: border-box; font: inherit; }
textarea { min-height: 7rem; font-family: Consolas, monospace; font-size: 0.85rem; }
button, .button { background: #0b5cab; color: #fff; border: 0; padding: 0.45rem 0.8rem; text-decoration: none; display: inline-block; }
button.quiet { background: #5c6770; }
.error { color: #8d1d1d; }
.note { color: #3d4a57; }
hr.split { border: 0; border-top: 2px solid #1c2430; margin: 1.75rem 0 0.25rem; }
td.tick { width: 2.5rem; text-align: center; }
td.tick form { margin: 0; }
td.tick input { width: 1.1rem; height: 1.1rem; }
td.about { font-size: 0.9rem; color: #3d4a57; }
"""


def is_admin_path(path: str) -> bool:
    normalised = path.split("?", 1)[0]
    return normalised == "/admin" or normalised.startswith("/admin/")


def handle_admin(
    engine: MockEngine,
    method: str,
    path: str,
    query: dict[str, str] | None,
    headers: dict[str, str] | None,
    body: bytes | None,
    content_type: str,
    *,
    https: bool,
) -> MockResponse:
    settings = engine.settings
    if not settings.admin_password or not settings.admin_session_secret:
        return _page(503, _layout("Admin portal", "<p>The admin portal is not configured.</p>", signed_in=False))
    path_only = _normalise(path)
    header_map = headers or {}
    form = _parse_form(content_type, body or b"")
    session = _read_session(header_map, settings.admin_session_secret)
    if path_only == "/admin/login":
        return _login(engine, method, form, session, https=https, failed=False)
    if path_only == "/admin/logout" and method.upper() == "POST":
        if session is None or not _token_ok(form, session):
            return _redirect("/admin/login", https=https)
        return _redirect("/admin/login", https=https, clear_cookie=True)
    if session is None:
        return _redirect("/admin/login", https=https)
    if method.upper() == "POST" and not _token_ok(form, session):
        return _page(403, _layout("Admin portal", "<p class=\"error\">The form could not be confirmed. Reload the page and try again.</p>", signed_in=True, token=session))
    if path_only == "/admin" and method.upper() == "GET":
        return _routes_page(engine, query or {}, session)
    if path_only == "/admin/interest" and method.upper() == "POST":
        return _set_interest(engine, form, session, https=https)
    if path_only == "/admin/upload" and method.upper() == "POST":
        return _upload_all(engine, form, session, https=https)
    if path_only == "/admin/route" and method.upper() == "GET":
        return _route_page(engine, query or {}, session, error="")
    if path_only == "/admin/route" and method.upper() == "POST":
        return _route_post(engine, form, session, https=https)
    return _page(404, _layout("Admin portal", "<p>That admin page does not exist.</p>", signed_in=True, token=session))


def _login(engine: MockEngine, method: str, form: dict[str, str], session: str | None, *, https: bool, failed: bool) -> MockResponse:
    if session is not None and method.upper() == "GET":
        return _redirect("/admin", https=https)
    if method.upper() == "POST":
        username = form.get("username") or ""
        password = form.get("password") or ""
        username_ok = _secrets_equal(username, "admin")
        password_ok = _secrets_equal(password, engine.settings.admin_password)
        if username_ok and password_ok:
            token = _sign_session(engine.settings.admin_session_secret)
            return _redirect("/admin", https=https, cookie=_cookie(token, https=https, clear=False))
        failed = True
    message = "<p class=\"error\" role=\"alert\">Sign-in failed.</p>" if failed else ""
    body = f"""
    <h1>Sign in</h1>
    {message}
    <form method="post" action="/admin/login" class="card">
      <label for="username">Username</label>
      <input id="username" name="username" type="text" autocomplete="username" required>
      <label for="password">Password</label>
      <input id="password" name="password" type="password" autocomplete="current-password" required>
      <p><button type="submit">Sign in</button></p>
    </form>
    """
    status = 401 if failed else 200
    return _page(status, _layout("Sign in", body, signed_in=False))


def _routes_page(engine: MockEngine, query: dict[str, str], token: str, error: str = "") -> MockResponse:
    interests = set(engine.store.list_interests())
    chosen = [operation for operation in engine.operations if route_key(_route_method(operation), operation.path_template) in interests]
    if chosen:
        interest_table = _route_table(engine, chosen, interests, token)
    else:
        interest_table = "<p class=\"note\">Tick a route below to keep it in this list.</p>"
    note = ""
    if error:
        note = f"<p class=\"error\" role=\"alert\">{html.escape(error)}</p>"
    elif query.get("uploaded"):
        note = f"<p class=\"note\" role=\"status\">Loaded {html.escape(query.get('uploaded', '0'))} row(s).</p>"
    upload = _upload_form("/admin/upload", token, "Upload a CSV in the same shape as the fixture template. Every row in the file is saved.")
    body = f"""
    <h1>API routes</h1>
    <p>Tick a route to keep it in APIs of interest. Open a path to edit the responses stored for it.</p>
    {note}
    <h2>APIs of interest</h2>
    {interest_table}
    <hr class="split">
    <h2>All APIs</h2>
    {_route_table(engine, list(engine.operations), interests, token)}
    {upload}
    """
    return _page(200, _layout("API routes", body, signed_in=True, token=token))


def _route_table(engine: MockEngine, operations: list[Operation], interests: set[str], token: str) -> str:
    rows = []
    for operation in operations:
        method = _route_method(operation)
        key = route_key(method, operation.path_template)
        count = len(engine.store.list_for_route(operation.method, operation.path_template))
        href = "/admin/route?" + urlencode({"method": method, "path": operation.path_template})
        rows.append(
            "<tr>"
            f"<td class=\"tick\">{_interest_box(method, operation.path_template, token, key in interests)}</td>"
            f"<td>{html.escape(method)}</td>"
            f"<td><a href=\"{html.escape(href)}\">{html.escape(operation.path_template)}</a></td>"
            f"<td class=\"about\">{html.escape(_plain(operation.summary))}</td>"
            f"<td class=\"about\">{html.escape(_plain(operation.description))}</td>"
            f"<td>{count}</td>"
            "</tr>"
        )
    return (
        "<div class=\"wrap\"><table>"
        "<thead><tr><th scope=\"col\">Interest</th><th scope=\"col\">Method</th><th scope=\"col\">Path</th><th scope=\"col\">Summary</th><th scope=\"col\">Description</th><th scope=\"col\">Rows</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table></div>"
    )


def _plain(value: str) -> str:
    return " ".join(value.replace("\r", " ").split())


def _interest_box(method: str, path: str, token: str, checked: bool) -> str:
    checked_attr = " checked" if checked else ""
    return (
        "<form method=\"post\" action=\"/admin/interest\">"
        f"<input type=\"hidden\" name=\"token\" value=\"{html.escape(token)}\">"
        f"<input type=\"hidden\" name=\"method\" value=\"{html.escape(method)}\">"
        f"<input type=\"hidden\" name=\"path\" value=\"{html.escape(path)}\">"
        "<input type=\"hidden\" name=\"selected\" value=\"0\">"
        f"<input type=\"checkbox\" name=\"selected\" value=\"1\" aria-label=\"API of interest for {html.escape(method)} {html.escape(path)}\"{checked_attr} onchange=\"this.form.requestSubmit()\">"
        "</form>"
    )


def _set_interest(engine: MockEngine, form: dict[str, str], token: str, *, https: bool) -> MockResponse:
    method = (form.get("method") or "").upper()
    path = form.get("path") or ""
    if _find_operation(engine.operations, method, path) is None:
        return _routes_page(engine, {}, token, error="That route is not in the OpenAPI file.")
    current = set(engine.store.list_interests())
    key = route_key(method, path)
    if form.get("selected") == "1":
        current.add(key)
    else:
        current.discard(key)
    engine.store.save_interests(sorted(current))
    return _redirect("/admin", https=https)


def _route_page(
    engine: MockEngine,
    query: dict[str, str],
    token: str,
    error: str,
    draft: dict[str, str] | None = None,
) -> MockResponse:
    method = (query.get("method") or "").upper()
    path = query.get("path") or ""
    operation = _find_operation(engine.operations, method, path)
    if operation is None:
        return _page(404, _layout("Route", "<p>That route is not in the OpenAPI file.</p>", signed_in=True, token=token))
    fixtures = sorted(engine.store.list_for_route(method, path), key=lambda row: row.scenario)
    forms = []
    draft_used = False
    for fixture in fixtures:
        key = match_sort_key(fixture.path_params, fixture.query, fixture.request)
        fields = _fields_from_fixture(fixture)
        if draft and draft.get("original_key") == key:
            fields = draft
            draft_used = True
        forms.append(_row_form(method, path, token, fields, error if draft and draft.get("original_key") == key else ""))
    add_fields = {
        "original_key": "",
        "scenario": "new",
        "status": "200",
        "path_params": "{}",
        "query": "{}",
        "request": "{}",
        "body": "{}",
    }
    add_error = ""
    if draft and not draft.get("original_key"):
        add_fields = draft
        add_error = error
        draft_used = True
    if error and not draft_used:
        add_error = error
    notice = ""
    if query.get("saved") == "1":
        notice = "<p class=\"note\" role=\"status\">Saved. The API will return this data on the next call.</p>"
    if query.get("deleted") == "1":
        notice = "<p class=\"note\" role=\"status\">Deleted.</p>"
    if query.get("uploaded"):
        notice = f"<p class=\"note\" role=\"status\">Loaded {html.escape(query.get('uploaded', '0'))} row(s) for this route.</p>"
    back = "<p><a href=\"/admin\">All routes</a></p>"
    heading = f"<h1>{html.escape(method)} {html.escape(path)}</h1>"
    intro = "<p>Path parameters, query, and request JSON choose the row. The response JSON is what the API returns.</p>"
    upload = _upload_form(
        "/admin/route?" + urlencode({"method": method, "path": path}),
        token,
        "Upload a CSV. Only rows for this method and path are saved.",
        extra={"action": "upload", "method": method, "path": path},
    )
    body = back + heading + intro + notice + "".join(forms) + "<h2>Add a row</h2>" + _row_form(method, path, token, add_fields, add_error) + upload
    return _page(400 if error else 200, _layout(f"{method} {path}", body, signed_in=True, token=token))


def _route_post(engine: MockEngine, form: dict[str, str], token: str, *, https: bool) -> MockResponse:
    method = (form.get("method") or "").upper()
    path = form.get("path") or ""
    action = form.get("action") or "save"
    if action == "upload":
        return _upload_route(engine, form, token, https=https)
    if action == "delete":
        original = form.get("original_key") or ""
        if original:
            engine.store.delete(method, path, original)
        return _redirect(_route_location(method, path, deleted="1"), https=https)
    error = _save_row(engine, method, path, form)
    if error:
        return _route_page(engine, {"method": method, "path": path}, token, error, draft=form)
    return _redirect(_route_location(method, path, saved="1"), https=https)


def _upload_all(engine: MockEngine, form: dict[str, str], token: str, *, https: bool) -> MockResponse:
    text = form.get("csv") or form.get("csv_text") or ""
    try:
        rows = fixtures_from_csv(text)
    except json.JSONDecodeError:
        return _routes_page(engine, {}, token, "The CSV contains invalid JSON.")
    for fixture in rows:
        engine.store.put(fixture)
    return _redirect(f"/admin?uploaded={len(rows)}", https=https)


def _upload_route(engine: MockEngine, form: dict[str, str], token: str, *, https: bool) -> MockResponse:
    method = (form.get("method") or "").upper()
    path = form.get("path") or ""
    text = form.get("csv") or form.get("csv_text") or ""
    try:
        rows = fixtures_from_csv(text)
    except json.JSONDecodeError:
        return _route_page(engine, {"method": method, "path": path}, token, "The CSV contains invalid JSON.")
    matched = [row for row in rows if row.method.upper() == method and row.path_template == path]
    for fixture in matched:
        engine.store.put(fixture)
    if not matched:
        return _route_page(engine, {"method": method, "path": path}, token, "The CSV has no rows for this route.")
    return _redirect(_route_location(method, path, uploaded=str(len(matched))), https=https)


def _save_row(engine: MockEngine, method: str, path: str, form: dict[str, str]) -> str:
    if _find_operation(engine.operations, method, path) is None:
        return "That route is not in the OpenAPI file."
    try:
        path_params = json.loads(form.get("path_params") or "{}")
        query = json.loads(form.get("query") or "{}")
        request = json.loads(form.get("request") or "{}")
        body = json.loads(form.get("body") or "null")
        status = int((form.get("status") or "200").strip())
    except (json.JSONDecodeError, ValueError):
        return "Check the status and the JSON fields. Path parameters, query, and request must be JSON objects."
    if not isinstance(path_params, dict) or not isinstance(query, dict) or not isinstance(request, dict):
        return "Path parameters, query, and request must be JSON objects."
    if status < 100 or status > 599:
        return "Status must be an HTTP status code."
    scenario = (form.get("scenario") or "default").strip() or "default"
    fixture = Fixture(
        method=method,
        path_template=path,
        status=status,
        body=body,
        query=_tokens(query),
        scenario=scenario,
        path_params=_tokens(path_params),
        request=_tokens(request),
    )
    original = form.get("original_key") or ""
    new_key = match_sort_key(fixture.path_params, fixture.query, fixture.request)
    if original and original != new_key:
        engine.store.delete(method, path, original)
    engine.store.put(fixture)
    return ""


def _row_form(method: str, path: str, token: str, fields: dict[str, str], error: str) -> str:
    error_html = f"<p class=\"error\" role=\"alert\">{html.escape(error)}</p>" if error else ""
    delete = ""
    if fields.get("original_key"):
        delete = (
            "<button class=\"quiet\" type=\"submit\" name=\"action\" value=\"delete\">Delete</button>"
        )
    return f"""
    <form method="post" action="/admin/route" class="card">
      {error_html}
      <input type="hidden" name="token" value="{html.escape(token)}">
      <input type="hidden" name="method" value="{html.escape(method)}">
      <input type="hidden" name="path" value="{html.escape(path)}">
      <input type="hidden" name="original_key" value="{html.escape(fields.get("original_key") or "")}">
      <label>Scenario <input name="scenario" type="text" value="{html.escape(fields.get("scenario") or "")}"></label>
      <label>HTTP status <input name="status" type="number" value="{html.escape(fields.get("status") or "200")}"></label>
      <label>Path parameters <textarea name="path_params">{html.escape(fields.get("path_params") or "{}")}</textarea></label>
      <label>Query <textarea name="query">{html.escape(fields.get("query") or "{}")}</textarea></label>
      <label>Request JSON <textarea name="request">{html.escape(fields.get("request") or "{}")}</textarea></label>
      <label>Response JSON <textarea name="body">{html.escape(fields.get("body") or "{}")}</textarea></label>
      <p><button type="submit" name="action" value="save">Save</button> {delete}</p>
    </form>
    """


def _upload_form(action: str, token: str, description: str, extra: dict[str, str] | None = None) -> str:
    hidden = "".join(
        f"<input type=\"hidden\" name=\"{html.escape(key)}\" value=\"{html.escape(value)}\">" for key, value in (extra or {}).items()
    )
    return f"""
    <form method="post" action="{html.escape(action)}" enctype="multipart/form-data" class="card">
      <h2>Upload CSV</h2>
      <p>{html.escape(description)}</p>
      <input type="hidden" name="token" value="{html.escape(token)}">
      {hidden}
      <label>CSV file <input name="csv" type="file" accept=".csv,text/csv"></label>
      <p><button type="submit">Upload</button></p>
    </form>
    """


def _fields_from_fixture(fixture: Fixture) -> dict[str, str]:
    return {
        "original_key": match_sort_key(fixture.path_params, fixture.query, fixture.request),
        "scenario": fixture.scenario,
        "status": str(fixture.status),
        "path_params": json.dumps(fixture.path_params, indent=2, sort_keys=True),
        "query": json.dumps(fixture.query, indent=2, sort_keys=True),
        "request": json.dumps(fixture.request, indent=2, sort_keys=True),
        "body": json.dumps(fixture.body, indent=2, sort_keys=True),
    }


def _find_operation(operations: list[Operation], method: str, path: str) -> Operation | None:
    for operation in operations:
        if operation.method.upper() == method.upper() and operation.path_template == path:
            return operation
    return None


def _route_method(operation: Operation) -> str:
    return operation.method.upper()


def _route_location(method: str, path: str, **flags: str) -> str:
    params = {"method": method, "path": path}
    params.update({key: value for key, value in flags.items() if value})
    return "/admin/route?" + urlencode(params)


def _layout(title: str, body: str, *, signed_in: bool, token: str = "") -> str:
    sign_out = ""
    if signed_in:
        sign_out = (
            "<form method=\"post\" action=\"/admin/logout\">"
            f"<input type=\"hidden\" name=\"token\" value=\"{html.escape(token)}\">"
            "<button class=\"quiet\" type=\"submit\">Sign out</button></form>"
        )
    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>{PAGE_STYLE}</style>
</head>
<body>
  <header><strong>API data</strong>{sign_out}</header>
  <main>{body}</main>
</body>
</html>
"""


def _page(status: int, markup: str, cookie: str | None = None) -> MockResponse:
    cookies = (cookie,) if cookie else ()
    return MockResponse(status=status, body=markup, headers=dict(HTML_HEADERS), raw=True, cookies=cookies)


def _redirect(location: str, *, https: bool, cookie: str | None = None, clear_cookie: bool = False) -> MockResponse:
    if clear_cookie:
        cookie = _cookie("", https=https, clear=True)
    headers = dict(HTML_HEADERS)
    headers["location"] = location
    cookies = (cookie,) if cookie else ()
    return MockResponse(status=303, body="", headers=headers, raw=True, cookies=cookies)


def _cookie(token: str, *, https: bool, clear: bool) -> str:
    parts = [f"{COOKIE_NAME}={token}", "HttpOnly", "SameSite=Strict", "Path=/admin"]
    if https:
        parts.append("Secure")
    parts.append("Max-Age=0" if clear else f"Max-Age={SESSION_SECONDS}")
    return "; ".join(parts)


def _sign_session(secret: str) -> str:
    expires = int(time.time()) + SESSION_SECONDS
    payload = f"admin.{expires}".encode()
    signature = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    return f"{_b64(payload)}.{_b64(signature)}"


def _read_session(headers: dict[str, str], secret: str) -> str | None:
    raw_cookie = ""
    for key, value in headers.items():
        if key.lower() == "cookie":
            raw_cookie = value
    token = ""
    for piece in raw_cookie.split(";"):
        name, _, value = piece.strip().partition("=")
        if name == COOKIE_NAME:
            token = value
    if not token or not _session_valid(secret, token):
        return None
    return token


def _session_valid(secret: str, token: str) -> bool:
    payload_b64, dot, signature_b64 = token.partition(".")
    if not dot:
        return False
    try:
        payload = _b64decode(payload_b64)
        signature = _b64decode(signature_b64)
    except ValueError:
        return False
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        return False
    text = payload.decode("utf-8", errors="replace")
    role, _, expires_text = text.partition(".")
    if role != "admin":
        return False
    try:
        expires = int(expires_text)
    except ValueError:
        return False
    return expires > int(time.time())


def _token_ok(form: dict[str, str], session: str) -> bool:
    presented = form.get("token") or ""
    return _secrets_equal(presented, session)


def _secrets_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(left.encode()).digest(), hashlib.sha256(right.encode()).digest())


def _b64(value: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def _b64decode(value: str) -> bytes:
    import base64

    padding = "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(value + padding)
    except Exception as exc:
        raise ValueError("invalid token") from exc


def _parse_form(content_type: str, body: bytes) -> dict[str, str]:
    if len(body) > MAX_BODY_BYTES:
        return {}
    if "multipart/form-data" in content_type.lower():
        return _parse_multipart(content_type, body)
    parsed = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    return {key: values[-1] for key, values in parsed.items()}


def _parse_multipart(content_type: str, body: bytes) -> dict[str, str]:
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode()
    message = message_from_bytes(header + body, policy=default)
    fields: dict[str, str] = {}
    if not message.is_multipart():
        return fields
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True)
        if isinstance(payload, bytes):
            fields[str(name)] = payload.decode("utf-8", errors="replace")
    return fields


def _normalise(path: str) -> str:
    path_only = path.split("?", 1)[0]
    if len(path_only) > 1 and path_only.endswith("/"):
        return path_only[:-1]
    return path_only


def request_is_https(headers: dict[str, Any] | None) -> bool:
    for key, value in (headers or {}).items():
        if str(key).lower() == "x-forwarded-proto":
            return str(value).split(",")[0].strip().lower() == "https"
    return False
