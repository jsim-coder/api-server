from __future__ import annotations

import csv
import hashlib
import hmac
import html
import json
import os
import secrets
import time
import uuid
import urllib.error
from dataclasses import dataclass
from email import message_from_bytes
from email.policy import default
from io import StringIO
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

from api_server.callbacks import (
    TITLEALERT_CALLBACK_PATH,
    TITLEALERT_KIND,
    TITLE_CALLBACK_PATH,
    TITLE_KIND,
    callback_url_error,
    dumps_payload,
    post_callback,
    register_callback_addresses,
    title_alert_notification,
    title_order_notification,
)
from api_server.csv_templates import fixtures_from_csv, fixtures_to_csv
from api_server.engine import MockEngine, MockResponse
from api_server.examples import match_fields
from api_server.fixtures import Fixture, _tokens, match_sort_key, route_key
from api_server.openapi_load import Operation
from api_server.runtime import title_key
from api_server.session import (
    CHANGE_FIELDS,
    TEST_RUN_ID,
    end_test_session,
    parse_client_reference,
    registered_alerts,
    reset_test_session,
    split_title_key,
    start_test_session,
    stop_test_session,
    trigger_registered_alert,
    utc_now,
)
from api_server.transaction_logs import (
    CALL_LABELS,
    clip_log_value,
    enrich_log_rows,
    folio_label,
    format_log_when,
    is_loggable,
    logs_newest_first,
    matches_filters,
    newest_events,
    public_log_detail,
    public_log_row,
)

COOKIE_NAME = "api_server_admin"
SESSION_SECONDS = 12 * 60 * 60
MAX_BODY_BYTES = 1_000_000
LOCAL_WEBHOOK_BASE = "http://127.0.0.1:8000/api/webhooks"
CLOUD_WEBHOOK_BASE = "https://dbonyecxm6.execute-api.ap-southeast-2.amazonaws.com/api/webhooks"


def _webhook_bases() -> tuple[str, str]:
    local = (os.environ.get("API_SERVER_MITIGATE_LOCAL_WEBHOOK") or LOCAL_WEBHOOK_BASE).rstrip("/")
    cloud = (os.environ.get("API_SERVER_MITIGATE_CLOUD_WEBHOOK") or CLOUD_WEBHOOK_BASE).rstrip("/")
    return local, cloud


def mitigate_webhook_presets(*, alert: bool = False) -> tuple[tuple[str, str, str], ...]:
    del alert
    local, cloud = _webhook_bases()
    path = TITLE_CALLBACK_PATH
    return (
        ("local", "Mitigate local", f"{local}{path}"),
        ("cloud", "Mitigate cloud", f"{cloud}{path}"),
    )


WEBHOOK_PRESETS = mitigate_webhook_presets()
TITLEALERT_PRESETS = WEBHOOK_PRESETS
_LOGIN_FAILURES: dict[str, list[float]] = {}
_LOGIN_WINDOW_SECONDS = 300
_LOGIN_MAX_FAILURES = 8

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
header { display: flex; justify-content: space-between; align-items: center; gap: 1rem; padding: 1.25rem 0; }
header nav { display: flex; gap: 0.6rem; align-items: center; flex-wrap: wrap; }
a.button.test-nav { background: #0b3d6e; font-weight: 700; }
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
pre.card { white-space: pre-wrap; overflow-x: auto; font-family: Consolas, monospace; font-size: 0.85rem; }
hr.split { border: 0; border-top: 2px solid #1c2430; margin: 1.75rem 0 0.25rem; }
td.tick { width: 2.5rem; text-align: center; }
td.tick form { margin: 0; }
td.tick input { width: 1.1rem; height: 1.1rem; }
td.about { font-size: 0.9rem; color: #3d4a57; }
.grid-scroll { max-height: calc(100vh - 14rem); overflow: auto; border: 1px solid #d5dbe3; }
table.grid { border-collapse: separate; border-spacing: 0; }
table.grid thead th { position: sticky; z-index: 3; background: #fff; }
table.grid thead tr:first-child th { top: 0; z-index: 4; }
table.grid thead tr:nth-child(2) th { top: 2.6rem; }
table.grid th.group { text-align: center; font-size: 0.95rem; }
table.grid th.req, table.grid td.req { background: #e7eef6; }
table.grid thead th.req { background: #e7eef6; }
table.grid th.res, table.grid td.res { background: #fff4e5; }
table.grid thead th.res { background: #fff4e5; }
table.grid .res-start { border-left: 4px solid #1c2430; }
table.grid input[type="text"], table.grid input[type="number"] { width: 8rem; }
table.grid textarea { min-height: 5rem; min-width: 16rem; }
select { width: 100%; box-sizing: border-box; font: inherit; padding: 0.4rem 0.5rem; }
body.sim { background:
  radial-gradient(1200px 420px at 12% -10%, #d7ecff 0%, transparent 55%),
  radial-gradient(900px 380px at 100% 0%, #c9f3e1 0%, transparent 50%),
  #eef3f8; }
header { padding: 1rem 0; }
header strong { letter-spacing: 0.04em; }
a.button.test-nav { background: #07325a; border-radius: 999px; padding: 0.45rem 0.95rem; }
button, .button { border-radius: 999px; cursor: pointer; }
button.quiet { background: #5c6770; }
button.danger { background: #8d1d1d; }
.lede { color: #3d4a57; max-width: 52rem; }
.sim-panel { margin: 0 0 1.5rem; }
.sim-card {
  background: linear-gradient(180deg, #ffffff 0%, #f7fafc 100%);
  border: 1px solid #d5dbe3;
  border-radius: 18px;
  padding: 1.15rem 1.2rem 1.3rem;
  box-shadow: 0 10px 30px rgba(12, 36, 64, 0.06);
  margin: 1rem 0;
}
.sim-card h2 { margin-top: 0; }
.order-flow {
  display: flex; align-items: flex-start; list-style: none;
  margin: 0 0 1.1rem; padding: 12px 8px 8px;
  border: 1px solid #d5dbe3; border-radius: 18px;
  background: linear-gradient(180deg, #ffffff 0%, #f4f8fb 100%);
}
.order-flow-step {
  position: relative; flex: 1; display: flex; flex-direction: column;
  align-items: center; gap: 8px; text-align: center;
  color: #6b7784; font-size: 0.82rem; font-weight: 600;
}
.order-flow-step:not(:last-child)::before {
  content: ""; position: absolute; top: 13px;
  left: calc(50% + 18px); right: calc(-50% + 18px);
  height: 3px; border-radius: 99px; background: #d5dbe3;
}
.order-flow-step.is-complete:not(:last-child)::before { background: #07325a; }
.order-flow-step.is-current:not(:last-child)::before {
  background: linear-gradient(90deg, #1f8a4c 0%, #d5dbe3 100%);
}
.order-flow-mark {
  width: 26px; height: 26px; display: inline-flex; align-items: center; justify-content: center;
  border-radius: 50%; border: 2px solid #c5d0db; background: #fff; z-index: 1;
}
.order-flow-step.is-complete .order-flow-mark { border-color: #07325a; background: #07325a; }
.order-flow-step.is-current .order-flow-mark {
  width: 28px; height: 28px; border-color: #1f8a4c; background: #1f8a4c;
  box-shadow: 0 0 0 6px rgba(31, 138, 76, 0.16);
}
.order-flow-step.is-complete, .order-flow-step.is-current { color: #07325a; font-weight: 800; }
.sim-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 0.85rem; }
.sim-step {
  border: 1px solid #d5dbe3; border-radius: 14px; padding: 0.85rem 0.9rem;
  background: #fff; min-height: 8.5rem;
}
.sim-step.is-current { border-color: #1f8a4c; box-shadow: 0 0 0 3px rgba(31, 138, 76, 0.12); }
.sim-step h3 { margin: 0 0 0.35rem; font-size: 0.95rem; }
.sim-step p { margin: 0 0 0.7rem; font-size: 0.85rem; color: #3d4a57; }
.sim-step form { margin: 0; }
.sim-filter { display: flex; flex-wrap: wrap; gap: 0.8rem; align-items: end; margin: 0 0 0.9rem; }
.sim-filter label { margin: 0; }
.sim-filter select { width: auto; min-width: 16rem; }
.chip-row { display: flex; flex-wrap: wrap; gap: 0.45rem; margin: 0.4rem 0 0; }
.chip {
  display: inline-flex; flex-direction: column; gap: 0.1rem;
  background: #07325a; color: #fff; border-radius: 12px;
  padding: 0.35rem 0.65rem; font-size: 0.78rem;
}
.chip span { opacity: 0.72; font-size: 0.68rem; letter-spacing: 0.04em; text-transform: uppercase; }
.chip code { color: #fff; font-size: 0.78rem; }
.status-pill {
  display: inline-block; border-radius: 999px; padding: 0.15rem 0.6rem;
  font-size: 0.78rem; font-weight: 700; background: #dbe7f3; color: #07325a;
}
.status-pill.live { background: #d9f3e4; color: #146c3a; }
.status-pill.stopped { background: #fbe2c6; color: #8a4b00; }
.mono { font-family: Consolas, monospace; font-size: 0.82rem; }
.tx-filters { display: flex; flex-wrap: wrap; gap: 12px 16px; align-items: end; margin: 16px 0 12px; }
.tx-filters label { display: flex; flex-direction: column; gap: 6px; font-weight: 700; color: #0b3d6e; font-size: 0.85rem; margin: 0; }
.tx-filters select { min-width: 160px; width: auto; }
.tx-log-toolbar { display: flex; flex-wrap: wrap; align-items: end; justify-content: space-between; gap: 12px 16px; margin: 16px 0 12px; }
.tx-log-toolbar .tx-filters { margin: 0; flex: 1; }
.tag-filter-pill { display: block; box-sizing: border-box; width: 11rem; }
.tag-filter-pill select { appearance: none; width: 100%; box-sizing: border-box; min-height: 36px; padding: 0 28px 0 14px; border-radius: 999px; border: 1px solid #d5dbe3; background-color: #fff; color: #07325a; font: inherit; font-size: 0.9rem; font-weight: 700; cursor: pointer; }
.tag-filter-pill select.is-filtered { border-color: #07325a; }
.visually-hidden { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.tx-summary { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 0 0 12px; }
.tx-call-detail { margin-top: 4px; font-weight: 400; font-size: 0.82rem; color: #1c2430; overflow-wrap: anywhere; }
table.tx-log-table th.tx-call-col, table.tx-log-table td.tx-call-col { min-width: 22rem; width: 28%; }
table.tx-log-table th.tx-when-col, table.tx-log-table td.tx-when-col { white-space: nowrap; }
table.tx-log-table th.tx-status-col, table.tx-log-table td.tx-status-col { width: 6rem; max-width: 6.5rem; padding-left: 0.4rem; padding-right: 0.4rem; }
table.tx-log-table .tx-status-col .status-pill { width: auto; min-width: 0; padding: 0.15rem 0.45rem; font-size: 0.78rem; }
.tx-details-icon { width: 28px; height: 28px; display: inline-flex; color: #07325a; }
.tx-details-icon svg { width: 28px; height: 28px; }
.tx-pair { display: grid; gap: 20px; margin-top: 16px; }
@media (min-width: 960px) { .tx-pair { grid-template-columns: 1fr 1fr; align-items: start; } }
.tx-pair h2 { margin: 0 0 8px; font-size: 1rem; color: #111; }
.tx-kv thead th { font-size: 0.82rem; color: #111; font-weight: 800; }
.tx-kv.tx-request thead th { background: #e7eef6; }
.tx-kv.tx-response thead th { background: #fff4e5; }
.tx-kv td { vertical-align: top; overflow-wrap: anywhere; }
.tx-kv td:first-child { width: 38%; font-weight: 700; color: #0b3d6e; }
.status-pill.ok { background: #d9f3e4; color: #146c3a; }
.status-pill.fail { background: #f8d4d4; color: #8d1d1d; }
h1 { color: #111; }
@media (max-width: 800px) {
  .order-flow { overflow-x: auto; }
  .order-flow-label { font-size: 0.72rem; }
}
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
        return _login(engine, method, form, session, headers=header_map, https=https, failed=False)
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
    if path_only == "/admin/export" and method.upper() == "GET":
        return _export_csv(engine, query or {}, session)
    if path_only == "/admin/timing" and method.upper() == "POST":
        return _save_timing(engine, form, https=https)
    if path_only == "/admin/webhook" and method.upper() == "GET":
        return _webhook_page(engine, query or {}, session)
    if path_only == "/admin/webhook" and method.upper() == "POST":
        return _webhook_post(engine, form, session, https=https)
    if path_only == "/admin/scenario" and method.upper() == "GET":
        return _scenario_page(engine, session)
    if path_only == "/admin/scenario" and method.upper() == "POST":
        return _scenario_post(engine, form, session, https=https)
    if path_only == "/admin/transaction-logs" and method.upper() == "GET":
        try:
            return _transaction_logs_page(engine, query or {}, session)
        except Exception as error:
            return _admin_render_error("Transaction Logs", error, session)
    if path_only.startswith("/admin/transaction-logs/") and method.upper() == "GET":
        try:
            return _transaction_log_detail_page(engine, path_only.rsplit("/", 1)[-1], session)
        except Exception as error:
            return _admin_render_error("Transaction details", error, session)
    if path_only == "/admin/test" and method.upper() == "GET":
        try:
            return _test_page(engine, query or {}, session)
        except Exception as error:
            return _admin_render_error("InfoTrack simulator", error, session)
    if path_only == "/admin/test" and method.upper() == "POST":
        return _test_post(engine, form, session, https=https)
    if path_only == "/admin/route" and method.upper() == "GET":
        return _route_page(engine, query or {}, session, error="")
    if path_only == "/admin/route" and method.upper() == "POST":
        return _route_post(engine, form, session, https=https)
    return _page(404, _layout("Admin portal", "<p>That admin page does not exist.</p>", signed_in=True, token=session))


def _login(
    engine: MockEngine,
    method: str,
    form: dict[str, str],
    session: str | None,
    *,
    headers: dict[str, str],
    https: bool,
    failed: bool,
) -> MockResponse:
    if session is not None and method.upper() == "GET":
        return _redirect("/admin/test", https=https)
    if method.upper() == "POST":
        username = form.get("username") or ""
        password = form.get("password") or ""
        username_ok = _secrets_equal(username, "admin")
        password_ok = _secrets_equal(password, engine.settings.admin_password)
        if username_ok and password_ok:
            _clear_login_failures(headers)
            token = _sign_session(engine.settings.admin_session_secret)
            return _redirect("/admin/test", https=https, cookie=_cookie(token, https=https, clear=False))
        if _login_throttled(headers):
            return _page(429, _layout("Sign in", "<p class=\"error\" role=\"alert\">Too many failed sign-in attempts. Wait and try again.</p>", signed_in=False))
        failed = True
    message = "<p class=\"error\" role=\"alert\">Sign-in failed.</p>" if failed else ""
    body = f"""
    <h1>InfoTrack simulator</h1>
    <p class="lede">Sign in to configure a test session, register Mitigate webhooks, and watch the requests the mock receives.</p>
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
    elif query.get("timing") == "1":
        note = "<p class=\"note\" role=\"status\">Title order latency saved.</p>"
    delay_seconds, min_gets = engine.store.get_title_timing()
    timing = f"""
    <h2>Title order latency</h2>
    <p>InfoTrack accepts a title POST with an order id while <code>data</code> is still empty. Mitigate then polls GET until Complete. Use these controls to copy that wait, not to change the catalogue rows.</p>
    <form method="post" action="/admin/timing" class="card">
      <input type="hidden" name="token" value="{html.escape(token)}">
      <label for="delay_seconds">Seconds after POST before GET may complete</label>
      <input id="delay_seconds" name="delay_seconds" type="number" min="0" max="3600" value="{delay_seconds}">
      <label for="min_gets">GET polls that stay Waiting</label>
      <input id="min_gets" name="min_gets" type="number" min="0" max="90" value="{min_gets}">
      <p class="note">Zero and zero keep captured responses: POST Pending, GET the captured Complete/Error/Waiting body. Extra seconds or GET polls insert Waiting before that terminal GET.</p>
      <p><button type="submit">Save timing</button></p>
    </form>
    """
    upload = _upload_form("/admin/upload", token, "Upload a CSV in the same shape as the fixture template. Every row in the file is saved.")
    export = _export_card("/admin/export", "Download every stored row in the fixture file. To edit one API as a table, open that route and export there.")
    body = f"""
    <h1>API routes</h1>
    <p>Tick a route to keep it in APIs of interest. Open a path to edit the responses stored for it.</p>
    {note}
    <h2>APIs of interest</h2>
    {interest_table}
    <hr class="split">
    {timing}
    <p><a class="button" href="/admin/transaction-logs">Transaction Logs</a> <a class="button" href="/admin/test">InfoTrack simulator</a> <a class="button" href="/admin/webhook">Webhook</a> <a class="button" href="/admin/scenario">Scenario</a></p>
    <hr class="split">
    <h2>All APIs</h2>
    {_route_table(engine, list(engine.operations), interests, token)}
    {upload}
    {export}
    """
    return _page(200, _layout("API routes", body, signed_in=True, token=token))


WEBHOOK_EXAMPLES: dict[str, dict[str, Any]] = {
    "title": {
        "orderId": "307123",
        "orderStatus": "Complete",
        "displayStatus": "",
        "failureReason": "",
        "clientReference": "Reference-001",
        "statusDate": "11/06/2021",
        "href": "https://stagesearch.infotrack.com.au/services/au-api/v3/api/national/titles/307123",
        "titleOrders": [],
        "documentOrders": [{"orderId": 308989, "status": "Complete", "description": "Crown Plan 340"}],
    },
    "address": {
        "orderId": "82891484",
        "orderStatus": "Complete",
        "displayStatus": "",
        "failureReason": "",
        "clientReference": "Reference-001",
        "statusDate": "11/06/2021",
        "href": "https://stagesearch.infotrack.com.au/service/au-api/v3/api/national/titles/address/82891484",
        "titleOrders": [
            {
                "orderId": 82891488,
                "status": "Complete",
                "titleReference": "11023/340",
                "url": "https://stagesearch.infotrack.com.au/services/au-api/v3/api/national/titles/82891488",
                "documentOrders": [],
            }
        ],
        "documentOrders": [],
    },
    "document": {
        "orderId": "308123",
        "orderStatus": "Complete",
        "displayStatus": "",
        "failureReason": "",
        "clientReference": "Reference-002",
        "statusDate": "05/12/2025",
        "href": "https://stagesearch.infotrack.com.au/services/au-api/v3/api/national/documents/308123",
        "titleOrders": [],
        "documentOrders": [],
    },
    "error": {
        "orderId": "95719400",
        "orderStatus": "Error",
        "displayStatus": "The request could not be verified",
        "failureReason": "There was an error processing your request. 11067/782 could not be verified",
        "clientReference": "Reference-001",
        "statusDate": "03/03/2022",
        "href": "https://stagesearch.infotrack.com.au/service/au-api/v3/api/national/titles/95719394",
        "titleOrders": [],
    },
    "titlealert": title_alert_notification(
        order_id="307201",
        client_reference="Reference-001",
        state="NSW",
        folio="3/SP3434",
        changes=[{"description": "Mortgage registered", "statusDate": "11/06/2021", "identifier": "AM123"}],
    ),
}


def _save_timing(engine: MockEngine, form: dict[str, str], *, https: bool) -> MockResponse:
    delay_seconds = _clamp_int(form.get("delay_seconds"), 0, 3600)
    min_gets = _clamp_int(form.get("min_gets"), 0, 90)
    engine.store.save_title_timing(delay_seconds, min_gets)
    return _redirect("/admin?timing=1", https=https)


def _clamp_int(raw: str | None, minimum: int, maximum: int) -> int:
    try:
        value = int(str(raw or "").strip() or "0")
    except ValueError:
        return minimum
    return max(minimum, min(maximum, value))


def _webhook_page(
    engine: MockEngine,
    query: dict[str, str],
    token: str,
    *,
    error: str = "",
    url: str | None = None,
    payload: str | None = None,
    titlealert_url: str | None = None,
    titlealert_payload: str | None = None,
    result: tuple[int, str] | None = None,
) -> MockResponse:
    registered = engine.store.get_registered_webhooks()
    if url is None:
        url = registered["title"]
    if payload is None:
        payload = registered["title_payload"] or dumps_payload(WEBHOOK_EXAMPLES["title"])
    if titlealert_url is None:
        titlealert_url = registered["titlealert"]
    if titlealert_payload is None:
        titlealert_payload = registered["titlealert_payload"] or dumps_payload(WEBHOOK_EXAMPLES["titlealert"])
    notice = ""
    if error:
        notice = f"<p class=\"error\" role=\"alert\">{html.escape(error)}</p>"
    elif query.get("saved") == "1":
        notice = "<p class=\"note\" role=\"status\">Webhook addresses registered.</p>"
    result_html = ""
    if result is not None:
        status, body = result
        result_html = (
            "<h2>Callback response</h2>"
            f"<p class=\"note\" role=\"status\">HTTP {status}</p>"
            f"<pre class=\"card\">{html.escape(body)}</pre>"
        )
    examples = "".join(
        f"<button class=\"quiet\" type=\"submit\" name=\"action\" value=\"example-{html.escape(name)}\">{html.escape(label)}</button> "
        for name, label in (
            ("title", "Title reference"),
            ("address", "Address or owner"),
            ("document", "Document"),
            ("error", "Error"),
            ("titlealert", "Title alert"),
        )
    )
    body = f"""
    <p><a href="/admin">All routes</a></p>
    <h1>Webhook</h1>
    <p>InfoTrack delivers title-order completions and title-alert notifications on one TitlesApi.OrderCompleted URL. This mock stores that URL and POSTs the InfoTrack order-notification shape, signed with <code>X-InfoTrack-Webhook-Signature</code> (hex HMAC-SHA256 of the raw body, no prefix).</p>
    {notice}
    <form method="post" action="/admin/webhook" class="card">
      <input type="hidden" name="token" value="{html.escape(token)}">
      <h2>Register callback address</h2>
      <p>One-off registration. Title orders and title alerts POST <code>{html.escape(TITLE_CALLBACK_PATH)}</code>.</p>
      <label for="title-preset">Preset</label>
      <select id="title-preset">{_webhook_preset_options(url)}</select>
      <label for="url">Callback URL</label>
      <input id="url" name="url" type="text" value="{html.escape(url or titlealert_url)}">
      <p><button type="submit" name="action" value="register">Register</button></p>
    </form>
    <form method="post" action="/admin/webhook" class="card">
      <input type="hidden" name="token" value="{html.escape(token)}">
      <input type="hidden" name="url" value="{html.escape(url)}">
      <input type="hidden" name="titlealert_url" value="{html.escape(titlealert_url)}">
      <h2>Callback title order</h2>
      <label for="payload">Payload</label>
      <textarea id="payload" name="payload">{html.escape(payload)}</textarea>
      <p><button type="submit" name="action" value="send-title">Send title callback</button></p>
      <p>{examples}</p>
    </form>
    <form method="post" action="/admin/webhook" class="card">
      <input type="hidden" name="token" value="{html.escape(token)}">
      <input type="hidden" name="url" value="{html.escape(url)}">
      <input type="hidden" name="titlealert_url" value="{html.escape(titlealert_url)}">
      <h2>Callback title alert</h2>
      <label for="titlealert_payload">Payload</label>
      <textarea id="titlealert_payload" name="titlealert_payload">{html.escape(titlealert_payload)}</textarea>
      <p><button type="submit" name="action" value="send-titlealert">Send title-alert callback</button></p>
    </form>
    <script>
      (function () {{
        function bind(selectId, fieldId) {{
          var preset = document.getElementById(selectId);
          var urlField = document.getElementById(fieldId);
          if (!preset || !urlField) return;
          preset.addEventListener("change", function () {{
            if (preset.value) urlField.value = preset.value;
          }});
        }}
        bind("title-preset", "url");
      }})();
    </script>
    {result_html}
    """
    status_code = 400 if error else 200
    return _page(status_code, _layout("Webhook", body, signed_in=True, token=token))


def _webhook_post(engine: MockEngine, form: dict[str, str], token: str, *, https: bool) -> MockResponse:
    action = form.get("action") or "register"
    url = (form.get("url") or "").strip()
    titlealert_url = (form.get("titlealert_url") or url).strip() or url
    payload = form.get("payload") or ""
    titlealert_payload = form.get("titlealert_payload") or ""
    if action.startswith("example-"):
        example = WEBHOOK_EXAMPLES.get(action.removeprefix("example-"))
        if example is None:
            return _webhook_page(engine, {}, token, error="That example is not available.", url=url, payload=payload)
        filled = dumps_payload(example)
        if action == "example-titlealert":
            engine.store.save_registered_webhooks(titlealert_payload=filled)
            return _webhook_page(engine, {}, token, url=url, titlealert_url=titlealert_url, titlealert_payload=filled)
        engine.store.save_registered_webhooks(title_payload=filled)
        return _webhook_page(engine, {}, token, url=url, payload=filled, titlealert_url=titlealert_url)
    if len(payload) > 100_000 or len(titlealert_payload) > 100_000:
        return _webhook_page(engine, {}, token, error="The payload is too large.", url=url, payload=payload[:100_000])
    if action in {"send", "send-title", "send-titlealert"}:
        kind = TITLEALERT_KIND if action == "send-titlealert" else TITLE_KIND
        target = url or titlealert_url
        body = titlealert_payload if kind == TITLEALERT_KIND else payload
        error = callback_url_error(target, hosted=engine.settings.hosted, allowlist=engine.settings.webhook_allowlist)
        if error:
            return _webhook_page(
                engine,
                {},
                token,
                error=error,
                url=url,
                payload=payload,
                titlealert_url=titlealert_url,
                titlealert_payload=titlealert_payload,
            )
        try:
            json.loads(body)
        except json.JSONDecodeError:
            return _webhook_page(engine, {}, token, error="The payload must be JSON.", url=url, payload=payload)
        if kind == TITLEALERT_KIND:
            engine.store.save_registered_webhooks(titlealert_url=target, titlealert_payload=body)
        else:
            engine.store.save_registered_webhooks(title_url=target, title_payload=body)
        try:
            result = _deliver_callback(engine, "default", target, body, kind=kind)
        except urllib.error.URLError:
            return _webhook_page(engine, {}, token, error="The callback could not be reached.", url=url, payload=payload)
        return _webhook_page(
            engine,
            {},
            token,
            url=url,
            payload=payload,
            titlealert_url=titlealert_url,
            titlealert_payload=titlealert_payload,
            result=result,
        )
    if url:
        error = callback_url_error(url, hosted=engine.settings.hosted, allowlist=engine.settings.webhook_allowlist)
        if error:
            return _webhook_page(engine, {}, token, error=error, url=url, titlealert_url=titlealert_url)
    if titlealert_url:
        error = callback_url_error(titlealert_url, hosted=engine.settings.hosted, allowlist=engine.settings.webhook_allowlist)
        if error:
            return _webhook_page(engine, {}, token, error=error, url=url, titlealert_url=titlealert_url)
    register_callback_addresses(engine.store, title_url=url, titlealert_url=titlealert_url)
    return _redirect("/admin/webhook?saved=1", https=https)


def _post_callback(url: str, payload: str, secret: str = "", run_id: str = "") -> tuple[int, str]:
    info = post_callback(url, payload, secret=secret, run_id=run_id)
    if info.get("outcome") == "not_sent":
        raise urllib.error.URLError("not sent")
    return int(info.get("status") or 0), str(info.get("excerpt") or "")


def _deliver_callback(engine: MockEngine, run_id: str, url: str, payload: str, *, kind: str) -> tuple[int, str]:
    event_id = str(uuid.uuid4())
    body = payload
    try:
        parsed = json.loads(payload) if isinstance(payload, str) else payload
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict) and run_id and not parsed.get("testRunId"):
        parsed = {**parsed, "testRunId": run_id}
        body = json.dumps(parsed)
    parsed_ref = parse_client_reference(str((parsed or {}).get("clientReference") or "") if isinstance(parsed, dict) else "")
    path = urlparse(url).path or url
    queued = {
        "event_id": event_id,
        "kind": kind,
        "interaction": "webhook",
        "at": utc_now(),
        "method": "POST",
        "path": path,
        "url": url,
        "payload": body,
        "outcome": "queued",
        "client_reference": parsed_ref["client_reference"],
        "client_id": parsed_ref["client_id"],
        "session_key": parsed_ref["session_key"],
        "order_id": str((parsed or {}).get("orderId") or "") if isinstance(parsed, dict) else "",
        "state": str((parsed or {}).get("state") or "") if isinstance(parsed, dict) else "",
        "folio": str((parsed or {}).get("titleReference") or "") if isinstance(parsed, dict) else "",
        "request": clip_log_value(
            {
                "method": "POST",
                "path": path,
                "query": {},
                "path_params": {},
                "body": parsed if isinstance(parsed, dict) else {"body": body},
            }
        ),
        "response": {},
    }
    engine.store.save_event(run_id, queued)
    started = time.perf_counter()
    try:
        result = _post_callback(url, body, secret=engine.settings.webhook_secret, run_id=run_id)
    except urllib.error.URLError:
        queued["outcome"] = "not_sent"
        queued["duration_ms"] = int((time.perf_counter() - started) * 1000)
        engine.store.save_event(run_id, queued)
        raise
    queued["outcome"] = "delivered" if 200 <= result[0] < 300 else "rejected"
    queued["status"] = result[0]
    queued["status_code"] = result[0]
    queued["excerpt"] = result[1][:800]
    queued["duration_ms"] = int((time.perf_counter() - started) * 1000)
    queued["response"] = clip_log_value({"status_code": result[0], "body": result[1][:800]})
    engine.store.save_event(run_id, queued)
    return result


def _scenario_page(engine: MockEngine, token: str, error: str = "") -> MockResponse:
    orders = engine.store.list_orders("default")
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(order.order_id)}</td>"
        f"<td>{html.escape(order.kind)}</td>"
        f"<td>{html.escape(order.title_key)}</td>"
        f"<td>{html.escape(order.client_reference)}</td>"
        f"<td>v{order.pinned_version}</td>"
        "</tr>"
        for order in orders
    ) or "<tr><td colspan=\"5\">No simulated orders yet.</td></tr>"
    note = f"<p class=\"error\">{html.escape(error)}</p>" if error else ""
    body = f"""
    <h1>Scenario</h1>
    {note}
    <p>Search orders keep version 1. Activating version 2 updates the live title and queued notification. A later search returns version 2.</p>
    <div class="wrap"><table><thead><tr><th>Order</th><th>Kind</th><th>Title</th><th>Client reference</th><th>Pinned</th></tr></thead><tbody>{rows}</tbody></table></div>
    <form method="post" action="/admin/scenario" class="card">
      {_token_field(token)}
      <label for="state">State</label>
      <input id="state" name="state" type="text" value="NSW" required>
      <label for="folio">Title reference</label>
      <input id="folio" name="folio" type="text" required>
      <label for="data">Version 2 title data JSON</label>
      <textarea id="data" name="data">{{}}</textarea>
      <p><button type="submit">Activate version 2 and queue notification</button></p>
    </form>
    """
    return _page(400 if error else 200, _layout("Scenario", body, signed_in=True, token=token))


def _scenario_post(engine: MockEngine, form: dict[str, str], token: str, *, https: bool) -> MockResponse:
    state = (form.get("state") or "").strip().upper()
    folio = (form.get("folio") or "").strip()
    raw = form.get("data") or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return _scenario_page(engine, token, error="Version 2 data must be JSON.")
    key = title_key(state, folio)
    engine.store.put_title_version("default", key, 2, data)
    url, _payload = engine.store.get_webhook()
    related = [order for order in engine.store.list_orders("default") if order.title_key == key]
    payload = json.dumps(
        {
            "orderId": related[-1].order_id if related else "",
            "clientReference": related[-1].client_reference if related else "",
            "orderStatus": "Complete",
            "titleReference": folio,
            "state": state,
            "version": 2,
        }
    )
    engine.store.save_event(
        "default",
        {"kind": "activate", "title_key": key, "version": 2, "payload": payload, "outcome": "queued"},
    )
    if url:
        error = callback_url_error(url, hosted=engine.settings.hosted, allowlist=engine.settings.webhook_allowlist)
        if not error:
            try:
                _deliver_callback(engine, "default", url, payload, kind="title-change")
            except urllib.error.URLError:
                return _scenario_page(engine, token, error="Version 2 is active but the callback could not be reached.")
    return _redirect("/admin/scenario", https=https)


def _test_page(
    engine: MockEngine,
    query: dict[str, str],
    token: str,
    *,
    error: str = "",
    notice: str = "",
    callback: tuple[int, str] | None = None,
) -> MockResponse:
    session = engine.store.get_session(TEST_RUN_ID)
    enabled = bool(session.get("enabled"))
    registered = engine.store.get_registered_webhooks()
    url = registered["title"]
    titlealert_url = registered["titlealert"]
    client_filter = str(query.get("client") or "").strip()
    alerts = registered_alerts(engine.store, run_id=TEST_RUN_ID)
    orders = list(engine.store.list_orders(TEST_RUN_ID))
    events = list(reversed(engine.store.list_events(TEST_RUN_ID)))[:80]
    client_options = _client_options(events, orders, alerts)
    banner = ""
    if error:
        banner = f"<p class=\"error\" role=\"alert\">{html.escape(error)}</p>"
    elif notice:
        banner = f"<p class=\"note\" role=\"status\">{html.escape(notice)}</p>"
    elif query.get("started") == "1":
        banner = "<p class=\"note\" role=\"status\">Test session started. Simulated orders and title changes are active. Transaction logs keep recording regardless.</p>"
    elif query.get("reset") == "1":
        banner = "<p class=\"note\" role=\"status\">Created titles were removed. The InfoTrack catalogue reference set remains.</p>"
    elif query.get("stopped") == "1":
        banner = "<p class=\"note\" role=\"status\">Test session stopped. Transaction logs keep recording until you clear data.</p>"
    elif query.get("ended") == "1":
        banner = "<p class=\"note\" role=\"status\">Session data was cleared.</p>"
    elif query.get("saved") == "1":
        banner = "<p class=\"note\" role=\"status\">Webhook addresses registered.</p>"
    result_html = ""
    if callback is not None:
        result_html = (
            "<h2>Callback response</h2>"
            f"<p class=\"note\" role=\"status\">HTTP {callback[0]}</p>"
            f"<pre class=\"card\">{html.escape(callback[1])}</pre>"
        )
    local_presets = mitigate_webhook_presets()
    alert_presets = mitigate_webhook_presets(alert=True)
    if not str(url or "").strip():
        url = local_presets[0][2]
    if not str(titlealert_url or "").strip():
        titlealert_url = alert_presets[0][2]
    webhook_set = bool(str(registered["title"] or "").strip() or str(registered["titlealert"] or "").strip())
    has_reference = int(session.get("title_count") or 0) > 0 or bool(engine.store.list_reference_titles(TEST_RUN_ID))
    started_at = str(session.get("started_at") or "")
    stopped_at = str(session.get("stopped_at") or "")
    flow_states = _session_flow_states(
        webhook_set=webhook_set,
        has_reference=has_reference,
        enabled=enabled,
        started=bool(started_at),
        stopped=bool(stopped_at) or (bool(started_at) and not enabled),
    )
    if enabled:
        status_pill = "<span class=\"status-pill live\">Session live</span>"
    elif started_at:
        status_pill = "<span class=\"status-pill stopped\">Stopped</span>"
    else:
        status_pill = "<span class=\"status-pill\">Idle</span>"
    started = html.escape(started_at or "—")
    reset_at = html.escape(str(session.get("reset_at") or "—"))
    title_count = html.escape(str(session.get("title_count") or 0))
    if client_filter:
        alerts = [order for order in alerts if parse_client_reference(str(order.client_reference or ""))["client_id"] == client_filter]
        orders = [order for order in orders if parse_client_reference(str(order.client_reference or ""))["client_id"] == client_filter]
    searches = [order for order in orders if getattr(order, "kind", "") == "search"]
    alert_orders = [order for order in orders if getattr(order, "kind", "") == "alert"]
    alert_rows = "".join(_alert_row(order, token, client_filter) for order in alerts) or (
        "<tr><td colspan=\"5\">No title alerts have been registered for this client filter.</td></tr>"
    )
    search_rows = "".join(_backend_order_row(order) for order in reversed(searches)) or (
        "<tr><td colspan=\"8\">No title searches recorded yet.</td></tr>"
    )
    alert_observe_rows = "".join(_backend_alert_row(order) for order in reversed(alert_orders)) or (
        "<tr><td colspan=\"8\">No title alerts recorded yet.</td></tr>"
    )
    try:
        log_section = _transaction_logs_section(
            engine,
            query,
            heading=True,
            compact=True,
        )
    except Exception as error:
        log_section = (
            "<section class=\"sim-card\">"
            "<h1>Transaction Logs</h1>"
            "<p class=\"error\" role=\"alert\">Transaction logs could not be loaded.</p>"
            f"<p class=\"note\">{html.escape(type(error).__name__ + ': ' + str(error))}</p>"
            "</section>"
        )
    body = f"""
    {log_section}
    <section class="sim-panel">
      <h1>InfoTrack simulator</h1>
      {banner}
      <p class="lede">Drive a local InfoTrack stand-in for Mitigate. Register the webhook, restore the InfoTrack catalogue, then start a session for simulated orders and title-change callbacks. Transaction logs record every InfoTrack-shaped call, including when no session is running.</p>
      <p>Run id <code>{html.escape(TEST_RUN_ID)}</code>. Status {status_pill}. Started {started}. Last reset {reset_at}. Reference titles: {title_count}.</p>
      <div class="sim-card">
        <h2>Configure and Start Test Session</h2>
        {_session_flow_diagram(flow_states)}
        <div class="sim-grid">
          <article class="sim-step {flow_states['webhook']}">{_webhook_step(token, url, titlealert_url, client_filter)}</article>
          <article class="sim-step {flow_states['reset']}">
            <h3>Reset created titles</h3>
            <p>Remove titles created from address search or unknown alerts. Keep the original InfoTrack catalogue, then recopy that set into this session and wipe simulated orders.</p>
            <form method="post" action="/admin/test">{_test_fields(token, client_filter)}<button type="submit" name="action" value="reset">Reset created titles</button></form>
          </article>
          <article class="sim-step {flow_states['start']}">
            <h3>Start Test Session</h3>
            <p>Enable simulated orders and title-change workflow. Resume keeps existing orders if you previously stopped.</p>
            <form method="post" action="/admin/test">{_test_fields(token, client_filter)}<button type="submit" name="action" value="start" {"disabled" if enabled else ""}>Start Test Session</button></form>
          </article>
          <article class="sim-step {flow_states['stop']}">
            <h3>Stop test Session</h3>
            <p>Pause the simulated session. Transaction logs keep recording. Orders stay on screen.</p>
            <form method="post" action="/admin/test">{_test_fields(token, client_filter)}<button class="quiet" type="submit" name="action" value="stop" {"disabled" if not enabled else ""}>Stop test Session</button></form>
          </article>
          <article class="sim-step {flow_states['clear']}">
            <h3>clear data</h3>
            <p>Delete orders, events, and the working title copy. Webhook URLs are kept.</p>
            <form method="post" action="/admin/test">{_test_fields(token, client_filter)}<button class="danger" type="submit" name="action" value="end">clear data</button></form>
          </article>
        </div>
        <p class="note">Title-order presets are Mitigate local and Mitigate cloud. Title-alert uses the matching <span class="mono">{html.escape(TITLEALERT_CALLBACK_PATH)}</span> path.</p>
      </div>
      <div class="sim-card">
        <h2>Observe as backend</h2>
        <p>Filter by Mitigate client id (the six digits inside <code>M1O3…R…</code>). Title searches and title alerts reuse catalogue files and mint a new linkable OrderId per <code>clientReference</code>.</p>
        {_client_filter_form(client_filter, client_options)}
        <h3>Title searches</h3>
        <div class="wrap"><table>
          <thead><tr><th>OrderId</th><th>Source file</th><th>State</th><th>Folio</th><th>Client id</th><th>Client reference</th><th>Status</th></tr></thead>
          <tbody>{search_rows}</tbody>
        </table></div>
        <h3>Title alerts</h3>
        <p class="note">Each alert echoes the requested subscription period. Triggering a change webhook is the next stage.</p>
        <div class="wrap"><table>
          <thead><tr><th>OrderId</th><th>Period</th><th>State</th><th>Folio</th><th>Client id</th><th>Client reference</th><th>Status</th></tr></thead>
          <tbody>{alert_observe_rows}</tbody>
        </table></div>
      </div>
    </section>
    <script>
      (function () {{
        function bind(selectId, fieldId) {{
          var preset = document.getElementById(selectId);
          var urlField = document.getElementById(fieldId);
          if (!preset || !urlField) return;
          preset.addEventListener("change", function () {{
            if (preset.value) urlField.value = preset.value;
          }});
        }}
        bind("webhook-preset", "url");
      }})();
    </script>
    <h2>Registered alerts</h2>
    <p>Choose a field to mutate, then send the title-alert callback (and a title-order callback for the new search).</p>
    <div class="wrap"><table>
      <thead><tr><th>Title</th><th>Client reference</th><th>Alert order</th><th>Field</th><th></th></tr></thead>
      <tbody>{alert_rows}</tbody>
    </table></div>
    {result_html}
    <p class="note"><a href="/admin/scenario">Advanced JSON scenario</a> still pastes a full version-2 body.</p>
    """
    return _page(400 if error else 200, _layout("InfoTrack simulator", body, signed_in=True, token=token, simulator=True))


def _session_flow_states(
    *,
    webhook_set: bool,
    has_reference: bool,
    enabled: bool,
    started: bool,
    stopped: bool,
) -> dict[str, str]:
    if not webhook_set:
        current = "webhook"
    elif not has_reference:
        current = "reset"
    elif not started:
        current = "start"
    elif enabled:
        current = "stop"
    else:
        current = "clear"

    def mark(name: str, complete: bool) -> str:
        if name == current:
            return "is-current"
        if complete:
            return "is-complete"
        return "is-upcoming"

    return {
        "webhook": mark("webhook", webhook_set),
        "reset": mark("reset", has_reference),
        "start": mark("start", started),
        "stop": mark("stop", stopped and not enabled),
        "clear": mark("clear", False),
        "current": current,
    }


def _session_flow_diagram(states: dict[str, str]) -> str:
    steps = (
        ("webhook", "Set Webhook"),
        ("reset", "Reset created titles"),
        ("start", "Start Test Session"),
        ("stop", "Stop test Session"),
        ("clear", "clear data"),
    )
    items = "".join(
        "<li class=\"order-flow-step "
        f"{html.escape(states[key])}\">"
        "<span class=\"order-flow-mark\" aria-hidden=\"true\"></span>"
        f"<span class=\"order-flow-label\">{html.escape(label)}</span>"
        "</li>"
        for key, label in steps
    )
    return f"<ol class=\"order-flow\" aria-label=\"Simulator session flow\">{items}</ol>"


def _webhook_step(token: str, url: str, titlealert_url: str, client: str = "") -> str:
    return f"""
            <h3>Set Webhook</h3>
            <p>Register one Mitigate OrderCompleted URL. Title orders and title alerts use the same path.</p>
            <form method="post" action="/admin/test">
              {_test_fields(token, client)}
              <label for="webhook-preset">Preset</label>
              <select id="webhook-preset">{_webhook_preset_options(url or titlealert_url, presets=mitigate_webhook_presets())}</select>
              <label for="url">Callback URL</label>
              <input id="url" name="url" type="text" value="{html.escape(url or titlealert_url)}">
              <p><button type="submit" name="action" value="save-webhook">Set Webhook</button></p>
            </form>
    """


def _client_options(events: list[dict[str, Any]], orders: list[Any], alerts: list[Any]) -> list[tuple[str, str]]:
    found: dict[str, str] = {}
    def remember(reference: str) -> None:
        parsed = parse_client_reference(reference)
        if parsed["client_id"] and parsed["client_id"] not in found:
            found[parsed["client_id"]] = parsed["client_reference"]
    for event in events:
        remember(str(event.get("client_reference") or ""))
    for order in list(orders) + list(alerts):
        remember(str(getattr(order, "client_reference", "") or ""))
    return sorted(found.items())


def _client_filter_form(current: str, options: list[tuple[str, str]]) -> str:
    items = ['<option value="">All clients</option>']
    for client_id, sample in options:
        selected = " selected" if current == client_id else ""
        items.append(
            f'<option value="{html.escape(client_id)}"{selected}>'
            f"{html.escape(client_id)} — {html.escape(sample)}</option>"
        )
    return f"""
        <form method="get" action="/admin/test" class="sim-filter">
          <div>
            <label for="client">Client</label>
            <select id="client" name="client">{''.join(items)}</select>
          </div>
          <p><button type="submit">Filter</button></p>
        </form>
    """


def _backend_order_row(order: Any) -> str:
    parsed = parse_client_reference(str(order.client_reference or ""))
    state, folio = split_title_key(str(order.title_key or ""))
    source = str(getattr(order, "source_order_id", "") or "")
    file_name = f"{source}.pdf" if source else ""
    status = ""
    if isinstance(order.get_body, dict):
        status = str(order.get_body.get("status") or order.get_body.get("orderStatus") or "")
    return (
        "<tr>"
        f"<td class=\"mono\">{html.escape(str(order.order_id))}</td>"
        f"<td class=\"mono\">{html.escape(file_name)}</td>"
        f"<td>{html.escape(state)}</td>"
        f"<td>{html.escape(folio)}</td>"
        f"<td class=\"mono\">{html.escape(parsed['client_id'])}</td>"
        f"<td class=\"mono\">{html.escape(parsed['client_reference'])}</td>"
        f"<td>{html.escape(status)}</td>"
        "</tr>"
    )


def _backend_alert_row(order: Any) -> str:
    parsed = parse_client_reference(str(order.client_reference or ""))
    state, folio = split_title_key(str(order.title_key or ""))
    body = order.get_body if isinstance(order.get_body, dict) else {}
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    period = str(body.get("subscriptionPeriod") or data.get("subscriptionPeriod") or "")
    window = " ".join(part for part in (str(data.get("startDate") or ""), str(data.get("endDate") or "")) if part)
    status = str(body.get("status") or body.get("orderStatus") or "")
    return (
        "<tr>"
        f"<td class=\"mono\">{html.escape(str(order.order_id))}</td>"
        f"<td>{html.escape(period)}{('<br><span class=\"note\">' + html.escape(window) + '</span>') if window else ''}</td>"
        f"<td>{html.escape(state)}</td>"
        f"<td>{html.escape(folio)}</td>"
        f"<td class=\"mono\">{html.escape(parsed['client_id'])}</td>"
        f"<td class=\"mono\">{html.escape(parsed['client_reference'])}</td>"
        f"<td>{html.escape(status)}</td>"
        "</tr>"
    )


def _alert_row(order: Any, token: str, client: str = "") -> str:
    state, folio = split_title_key(order.title_key)
    options = "".join(
        f"<option value=\"{html.escape(field)}\">{html.escape(field)}</option>" for field in CHANGE_FIELDS
    )
    return (
        "<tr>"
        f"<td>{html.escape(state)} {html.escape(folio)}</td>"
        f"<td>{html.escape(order.client_reference)}</td>"
        f"<td>{html.escape(order.order_id)}</td>"
        "<td>"
        f"<form method=\"post\" action=\"/admin/test\">"
        f"{_test_fields(token, client)}"
        f"<input type=\"hidden\" name=\"title_key\" value=\"{html.escape(order.title_key)}\">"
        f"<select name=\"field\">{options}</select>"
        "</td><td>"
        "<button type=\"submit\" name=\"action\" value=\"trigger\">Trigger change</button>"
        "</form>"
        "</td></tr>"
    )


DETAILS_ICON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M7 4h7.2L19 8.8V20a1.4 1.4 0 0 1-1.4 1.4H7A1.4 1.4 0 0 1 5.6 20V5.4A1.4 1.4 0 0 1 7 4z" '
    'fill="none" stroke="currentColor" stroke-width="1.7"/>'
    '<path d="M14.2 4.2V9h4.6" fill="none" stroke="currentColor" stroke-width="1.7"/>'
    '<path d="M8.4 12.4h7.2M8.4 15.6h5.2M8.4 18.6h3.6" fill="none" stroke="currentColor" '
    'stroke-width="1.7" stroke-linecap="round"/></svg>'
)


def _listed_log_rows(
    engine: MockEngine,
    query: dict[str, str],
    recorded: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], int, int, bool, bool]:
    client_id = str(query.get("client") or query.get("client_id") or "").strip()
    call_kind = str(query.get("call") or "").strip()
    folio = str(query.get("folio") or "").strip()
    newest_first = logs_newest_first(str(query.get("order") or ""))
    offset = max(0, _as_int(query.get("offset"), 0))
    limit = min(100, max(1, _as_int(query.get("limit"), 40)))
    source = recorded if recorded is not None else [event for event in engine.store.list_all_events() if is_loggable(event)]
    rows = []
    for row in enrich_log_rows(newest_events(source)):
        if matches_filters(row, client_id=client_id, call_kind=call_kind, folio=folio):
            rows.append(row)
    rows.sort(key=lambda item: str(item.get("created_at") or ""), reverse=newest_first)
    page = rows[offset : offset + limit]
    return page, len(rows), offset, offset > 0, offset + limit < len(rows)


def _transaction_logs_page(engine: MockEngine, query: dict[str, str], token: str) -> MockResponse:
    body = _transaction_logs_section(engine, query, heading=True, compact=False)
    return _page(200, _layout("Transaction Logs", body, signed_in=True, token=token, simulator=True))


def _transaction_log_detail_page(engine: MockEngine, event_id: str, token: str) -> MockResponse:
    wanted = str(event_id or "").strip()
    event = engine.store.get_event(TEST_RUN_ID, wanted) if wanted else None
    if event is None and wanted:
        for item in engine.store.list_all_events():
            if str(item.get("event_id") or "") == wanted:
                event = item
                break
    if event is None:
        body = (
            "<h1>Transaction details</h1>"
            "<p class=\"error\" role=\"alert\">That transaction log was not found.</p>"
            "<p><a class=\"button\" href=\"/admin/transaction-logs\">Back to Transaction Logs</a></p>"
        )
        return _page(404, _layout("Transaction details", body, signed_in=True, token=token, simulator=True))
    detail = public_log_detail(event)
    folio = " ".join(part for part in (detail.get("state"), detail.get("folio_reference")) if part)
    status_line = " · ".join(
        part
        for part in (
            str(detail.get("company") or ""),
            str(detail.get("environment_label") or ""),
            folio,
            str(detail.get("created_at") or ""),
            f"HTTP {detail['status_code']}" if detail.get("status_code") else "",
        )
        if part
    )
    body = f"""
    <p class="note"><a href="/admin/transaction-logs">Back to Transaction Logs</a></p>
    <h1>{html.escape(str(detail.get("label") or "Transaction details"))}</h1>
    <p class="lede">{html.escape(status_line)}</p>
    <div class="tx-pair">
      <section>
        <h2>Request</h2>
        <div class="wrap"><table class="tx-kv tx-request">
          <thead><tr><th scope="col">Field</th><th scope="col">Value</th></tr></thead>
          <tbody>{_kv_rows(detail.get("request_rows"))}</tbody>
        </table></div>
      </section>
      <section>
        <h2>Response</h2>
        <div class="wrap"><table class="tx-kv tx-response">
          <thead><tr><th scope="col">Field</th><th scope="col">Value</th></tr></thead>
          <tbody>{_kv_rows(detail.get("response_rows"))}</tbody>
        </table></div>
      </section>
    </div>
    """
    return _page(200, _layout(str(detail.get("label") or "Transaction details"), body, signed_in=True, token=token, simulator=True))


def _transaction_logs_section(
    engine: MockEngine,
    query: dict[str, str],
    *,
    heading: bool,
    compact: bool,
) -> str:
    client_id = str(query.get("client") or query.get("client_id") or "").strip()
    call_kind = str(query.get("call") or "").strip()
    folio = str(query.get("folio") or "").strip()
    newest_first = logs_newest_first(str(query.get("order") or ""))
    order_value = "newest" if newest_first else "oldest"
    recorded = [event for event in engine.store.list_all_events() if is_loggable(event)]
    page, total, offset, has_prev, has_more = _listed_log_rows(engine, query, recorded)
    clients = sorted(
        {
            str(event.get("client_id") or "")
            for event in recorded
            if str(event.get("client_id") or "")
        }
    )
    client_options = ['<option value="">All clients</option>']
    for item in clients:
        selected = " selected" if item == client_id else ""
        client_options.append(
            f'<option value="{html.escape(item)}"{selected}>{html.escape(item)}</option>'
        )
    call_options = ['<option value="">All calls</option>']
    for key, label in CALL_LABELS.items():
        if key == "other":
            continue
        selected = " selected" if key == call_kind else ""
        call_options.append(
            f'<option value="{html.escape(key)}"{selected}>{html.escape(label)}</option>'
        )
    enriched = enrich_log_rows(newest_events(recorded))
    folio_values = sorted({folio_label(row) for row in enriched} - {""})
    folio_options = ['<option value="all">All folios</option>']
    for item in folio_values:
        selected = " selected" if item == folio else ""
        folio_options.append(
            f'<option value="{html.escape(item)}"{selected}>{html.escape(item)}</option>'
        )
    action = "/admin/test" if compact else "/admin/transaction-logs"
    rows = "".join(
        _tx_log_row(row, action=action, client_id=client_id, call_kind=call_kind, order=order_value)
        for row in page
    ) or (
        "<tr><td colspan=\"9\">No requests recorded yet. Start a test session, then call the mock from Mitigate.</td></tr>"
    )
    from_n = offset + 1 if page else 0
    to_n = offset + len(page)
    errors = sum(1 for row in page if not row.get("ok"))
    pager = ""
    filter_fields = {"client": client_id, "call": call_kind, "folio": folio, "order": order_value}
    if not compact:
        prev_q = urlencode({k: v for k, v in {**filter_fields, "offset": str(max(0, offset - 40))}.items() if v and v not in {"all", "newest"}})
        next_q = urlencode({k: v for k, v in {**filter_fields, "offset": str(offset + 40)}.items() if v and v not in {"all", "newest"}})
        back = f'<a class="button quiet" href="/admin/transaction-logs?{html.escape(prev_q)}">Back</a>' if has_prev else ""
        more = f'<a class="button quiet" href="/admin/transaction-logs?{html.escape(next_q)}">Load more</a>' if has_more else ""
        pager = f'<p class="tx-summary">{back} {more}</p>'
    else:
        pager = '<p class="note"><a href="/admin/transaction-logs">Open full Transaction Logs</a></p>'
    title = "<h1>Transaction Logs</h1>" if heading else "<h2>Transaction Logs</h2>"
    order_note = "Oldest first" if not newest_first else "Newest first"
    return f"""
    <section class="sim-card">
      {title}
      <p class="lede">Incoming InfoTrack-shaped calls and outbound Mitigate webhooks. Calls are recorded whether or not a test session is running. Filter by folio to follow search, poll, file, and webhook calls for one title in time order.</p>
      <div class="tx-log-toolbar">
      <form method="get" action="{action}" class="tx-filters" onchange="this.submit()">
        <input type="hidden" name="order" value="{html.escape(order_value)}">
        <label>Client ID <select name="client">{''.join(client_options)}</select></label>
        <label>Call <select name="call">{''.join(call_options)}</select></label>
        <label>Folio <select name="folio">{''.join(folio_options)}</select></label>
      </form>
      <form method="get" action="{action}" class="tag-filter-pill">
        <input type="hidden" name="client" value="{html.escape(client_id)}">
        <input type="hidden" name="call" value="{html.escape(call_kind)}">
        <input type="hidden" name="folio" value="{html.escape(folio or 'all')}">
        <label><span class="visually-hidden">Sort by time</span>
        <select name="order" class="{'is-filtered' if not newest_first else ''}" aria-label="Sort by time" onchange="this.form.submit()">
          <option value="newest"{" selected" if newest_first else ""}>Newest first</option>
          <option value="oldest"{"" if newest_first else " selected"}>Oldest first</option>
        </select>
        </label>
      </form>
      </div>
      <div class="tx-summary">
        <span class="status-pill">{total} matching</span>
        <span class="status-pill {'fail' if errors else 'ok'}">{errors} unsuccessful</span>
        <span class="note">{order_note}. Showing {from_n}–{to_n}.</span>
      </div>
      <div class="wrap"><table class="tx-log-table">
        <thead><tr>
          <th scope="col" class="tx-when-col">When</th>
          <th scope="col" class="tx-call-col">Call</th>
          <th scope="col">Folio</th>
          <th scope="col" class="tx-status-col">Status</th>
          <th scope="col">Details</th>
          <th scope="col">Duration</th>
          <th scope="col">Client ID</th>
          <th scope="col">Company</th>
          <th scope="col">Environment</th>
        </tr></thead>
        <tbody>{rows}</tbody>
      </table></div>
      {pager}
    </section>
    """


def _tx_log_row(
    row: dict[str, Any],
    *,
    action: str = "/admin/transaction-logs",
    client_id: str = "",
    call_kind: str = "",
    order: str = "newest",
) -> str:
    folio = folio_label(row) or "—"
    if folio != "—":
        query = urlencode(
            {
                key: value
                for key, value in (("client", client_id), ("call", call_kind), ("folio", folio), ("order", order))
                if value and value not in {"all", "newest"}
            }
        )
        folio_html = (
            f'<a href="{html.escape(action)}?{html.escape(query)}" title="Show calls for this folio">'
            f"{html.escape(folio)}</a>"
        )
    else:
        folio_html = "—"
    extra = " · ".join(
        part
        for part in (
            f"Order id {row['client_reference']}" if row.get("client_reference") else "",
            f"Provider {row['provider_order_id']}" if row.get("provider_order_id") else "",
            f"{row.get('method') or ''} {row.get('path') or ''}".strip(),
            str(row.get("error") or ""),
        )
        if part
    )
    extra_html = f'<div class="tx-call-detail">{html.escape(extra)}</div>' if extra else ""
    status = str(row.get("status_code") or "Failed")
    tone = "ok" if row.get("ok") else "fail"
    duration = f"{row['duration_ms']} ms" if row.get("duration_ms") else "—"
    href = "/admin/transaction-logs/" + html.escape(str(row.get("event_id") or ""))
    return (
        "<tr>"
        f"<td class=\"tx-when-col\">{html.escape(format_log_when(str(row.get('created_at') or '')))}</td>"
        f"<td class=\"tx-call-col\">{html.escape(str(row.get('label') or ''))}{extra_html}</td>"
        f"<td>{folio_html}</td>"
        f"<td class=\"tx-status-col\"><span class=\"status-pill {tone}\">{html.escape(status)}</span></td>"
        f"<td><a class=\"tx-details-icon\" href=\"{href}\" title=\"Call details\" aria-label=\"Open call details\">{DETAILS_ICON}</a></td>"
        f"<td>{html.escape(duration)}</td>"
        f"<td>{html.escape(str(row.get('client_id') or '—'))}</td>"
        f"<td>{html.escape(str(row.get('company') or ''))}</td>"
        f"<td>{html.escape(str(row.get('environment_label') or ''))}</td>"
        "</tr>"
    )


def _kv_rows(rows: Any) -> str:
    if not isinstance(rows, list) or not rows:
        return "<tr><td colspan=\"2\">No fields stored for this side of the call.</td></tr>"
    return "".join(
        f"<tr><td>{html.escape(str(row.get('field') or ''))}</td><td>{html.escape(str(row.get('value') or ''))}</td></tr>"
        for row in rows
        if isinstance(row, dict)
    )


def _as_int(value: Any, default: int) -> int:
    try:
        if value is None or isinstance(value, bool):
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _admin_render_error(title: str, error: Exception, token: str) -> MockResponse:
    body = (
        f"<h1>{html.escape(title)}</h1>"
        "<p class=\"error\" role=\"alert\">This page could not be rendered.</p>"
        f"<p class=\"note\">{html.escape(type(error).__name__ + ': ' + str(error))}</p>"
    )
    return _page(500, _layout(title, body, signed_in=True, token=token, simulator=True))


def _test_redirect(*, https: bool, client: str = "", **flags: str) -> MockResponse:
    params = {key: value for key, value in flags.items() if value}
    if client:
        params["client"] = client
    location = "/admin/test"
    if params:
        location = "/admin/test?" + urlencode(params)
    return _redirect(location, https=https)


def _test_post(engine: MockEngine, form: dict[str, str], token: str, *, https: bool) -> MockResponse:
    action = form.get("action") or ""
    client = (form.get("client") or "").strip()
    if action == "start":
        start_test_session(engine.store, run_id=TEST_RUN_ID)
        return _test_redirect(https=https, client=client, started="1")
    if action == "reset":
        reset_test_session(engine.store, run_id=TEST_RUN_ID)
        return _test_redirect(https=https, client=client, reset="1")
    if action == "stop":
        stop_test_session(engine.store, run_id=TEST_RUN_ID)
        return _test_redirect(https=https, client=client, stopped="1")
    if action in {"end", "clear"}:
        end_test_session(engine.store, run_id=TEST_RUN_ID)
        return _test_redirect(https=https, client=client, ended="1")
    if action == "save-webhook":
        url = (form.get("url") or "").strip()
        register_callback_addresses(engine.store, title_url=url, titlealert_url=url)
        return _test_redirect(https=https, client=client, saved="1")
    if action == "trigger":
        result = trigger_registered_alert(
            engine,
            title_key_value=str(form.get("title_key") or ""),
            field=str(form.get("field") or ""),
            run_id=TEST_RUN_ID,
        )
        if not result.get("ok"):
            return _test_page(engine, {"client": client}, token, error=str(result.get("error") or "The trigger failed."))
        registered = engine.store.get_registered_webhooks()
        title_url = registered["title"]
        alert_url = registered["titlealert"]
        if not title_url.strip() and not alert_url.strip():
            return _test_page(
                engine,
                {"client": client},
                token,
                notice="Title field changed. Register callback addresses to send webhooks.",
            )
        last_callback: tuple[int, str] | None = None
        for kind, target, payload in (
            (TITLEALERT_KIND, alert_url, json.dumps(result.get("alert_payload") or {})),
            (TITLE_KIND, title_url, json.dumps(result.get("payload") or {})),
        ):
            if not str(target or "").strip():
                continue
            error = callback_url_error(target, hosted=engine.settings.hosted, allowlist=engine.settings.webhook_allowlist)
            if error:
                return _test_page(engine, {"client": client}, token, error=error)
            try:
                last_callback = _deliver_callback(engine, TEST_RUN_ID, target, payload, kind=kind)
            except urllib.error.URLError:
                return _test_page(
                    engine,
                    {"client": client},
                    token,
                    error="The title was changed but the callback could not be reached.",
                )
        return _test_page(
            engine,
            {"client": client},
            token,
            notice=f"Changed {form.get('field')} and sent callbacks for order {result.get('order_id')}.",
            callback=last_callback,
        )
    return _test_page(engine, {"client": client}, token, error="That action is not available.")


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
            f"<td>{html.escape(operation.spec_name)}</td>"
            f"<td>{html.escape(method)}</td>"
            f"<td><a href=\"{html.escape(href)}\">{html.escape(operation.path_template)}</a></td>"
            f"<td class=\"about\">{html.escape(_plain(operation.summary))}</td>"
            f"<td class=\"about\">{html.escape(_plain(operation.description))}</td>"
            f"<td>{count}</td>"
            "</tr>"
        )
    return (
        "<div class=\"wrap\"><table>"
        "<thead><tr><th scope=\"col\">Interest</th><th scope=\"col\">Spec</th><th scope=\"col\">Method</th><th scope=\"col\">Path</th><th scope=\"col\">Summary</th><th scope=\"col\">Description</th><th scope=\"col\">Rows</th></tr></thead>"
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
    if query.get("view") == "forms":
        return _forms_page(engine, query, token, error, draft)
    fixtures = sorted(engine.store.list_for_route(method, path), key=lambda row: row.scenario)
    columns = _table_columns(operation, fixtures)
    notice = ""
    if error:
        notice = f"<p class=\"error\" role=\"alert\">{html.escape(error)}</p>"
    elif query.get("saved") == "1":
        notice = "<p class=\"note\" role=\"status\">Saved. The API will return this data on the next call.</p>"
    elif query.get("deleted") == "1":
        notice = "<p class=\"note\" role=\"status\">Deleted.</p>"
    elif query.get("uploaded"):
        notice = f"<p class=\"note\" role=\"status\">Loaded {html.escape(query.get('uploaded', '0'))} row(s) for this route.</p>"
    back = _route_nav(method, path, forms=True)
    heading = _route_heading(operation)
    intro = "<p>Each sample is a row. The blue columns are the request. The amber columns are the response. Change a value such as client reference on every sample, then save.</p>"
    table = _samples_table(method, path, token, columns, fixtures, draft)
    export = _export_card(_export_href(method, path), "Download this API with the same columns as the table. Edit the file, then upload it below.")
    upload = _upload_form(
        "/admin/route?" + urlencode({"method": method, "path": path}),
        token,
        "Upload the CSV exported from this API. The file replaces the rows for this API.",
        extra={"action": "upload", "method": method, "path": path},
    )
    body = back + heading + intro + notice + table + export + upload
    return _page(400 if error else 200, _layout(f"{operation.spec_name} {method} {path}", body, signed_in=True, token=token))


def _forms_page(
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
        key = match_sort_key(fixture.path_params, fixture.query, fixture.request, fixture.scenario)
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
    if not error and query.get("saved") == "1":
        notice = "<p class=\"note\" role=\"status\">Saved. The API will return this data on the next call.</p>"
    elif not error and query.get("deleted") == "1":
        notice = "<p class=\"note\" role=\"status\">Deleted.</p>"
    elif not error and query.get("uploaded"):
        notice = f"<p class=\"note\" role=\"status\">Loaded {html.escape(query.get('uploaded', '0'))} row(s) for this route.</p>"
    intro = "<p>Path parameters, query, and request JSON choose the row. The response JSON is what the API returns.</p>"
    export = _export_card(_export_href(method, path), "Download this API with the same columns as the table. Edit the file, then upload it below.")
    upload = _upload_form(
        "/admin/route?" + urlencode({"method": method, "path": path, "view": "forms"}),
        token,
        "Upload the CSV exported from this API. The file replaces the rows for this API.",
        extra={"action": "upload", "method": method, "path": path, "view": "forms"},
    )
    body = (
        _route_nav(method, path, forms=False)
        + _route_heading(operation)
        + intro
        + notice
        + "".join(forms)
        + "<h2>Add a row</h2>"
        + _row_form(method, path, token, add_fields, add_error)
        + export
        + upload
    )
    return _page(400 if error else 200, _layout(f"{operation.spec_name} {method} {path}", body, signed_in=True, token=token))


def _route_heading(operation: Operation) -> str:
    method = _route_method(operation)
    title = f"{operation.spec_name} {method} {operation.path_template}"
    heading = f"<h1>{html.escape(title)}</h1>"
    summary = _plain(operation.summary)
    description = _plain(operation.description)
    if description and description != summary:
        summary = f"{summary} {description}".strip()
    if summary:
        heading += f"<p>{html.escape(summary)}</p>"
    return heading


def _route_nav(method: str, path: str, *, forms: bool) -> str:
    params = {"method": method, "path": path}
    if forms:
        params["view"] = "forms"
        label = "Forms"
    else:
        label = "Table"
    href = "/admin/route?" + urlencode(params)
    return f"<p><a href=\"/admin\">All routes</a> · <a href=\"{html.escape(href)}\">{label}</a></p>"


def _export_href(method: str, path: str) -> str:
    return "/admin/export?" + urlencode({"method": method, "path": path})


def _export_card(href: str, detail: str) -> str:
    return f"""
    <div class="card">
      <h2>Export CSV</h2>
      <p>{html.escape(detail)}</p>
      <p><a class="button" href="{html.escape(href)}">Export CSV</a></p>
    </div>
    """


def _route_post(engine: MockEngine, form: dict[str, str], token: str, *, https: bool) -> MockResponse:
    method = (form.get("method") or "").upper()
    path = form.get("path") or ""
    action = form.get("action") or "save"
    if action == "upload":
        return _upload_route(engine, form, token, https=https)
    if action == "delete-form":
        original = form.get("original_key") or ""
        if original:
            engine.store.delete(method, path, original)
        return _redirect(_route_location(method, path, view="forms", deleted="1"), https=https)
    if action == "save-form":
        error = _save_form(engine, method, path, form)
        if error:
            return _forms_page(engine, {"method": method, "path": path, "view": "forms"}, token, error, draft=form)
        return _redirect(_route_location(method, path, view="forms", saved="1"), https=https)
    error = _save_table(engine, method, path, form)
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
    view = form.get("view") or ""
    target = {"method": method, "path": path}
    if view == "forms":
        target["view"] = "forms"
    if _is_fixture_csv(text):
        try:
            rows = fixtures_from_csv(text)
        except json.JSONDecodeError:
            return _route_page(engine, target, token, "The CSV contains invalid JSON.")
        matched = [row for row in rows if row.method.upper() == method and row.path_template == path]
        if not matched:
            return _route_page(engine, target, token, "The CSV has no rows for this route.")
        for fixture in matched:
            engine.store.put(fixture)
        count = len(matched)
    else:
        error, count = _apply_table_csv(engine, method, path, text)
        if error:
            return _route_page(engine, target, token, error)
    flags = {"uploaded": str(count)}
    if view == "forms":
        flags["view"] = "forms"
    return _redirect(_route_location(method, path, **flags), https=https)


def _is_fixture_csv(text: str) -> bool:
    header = next(csv.reader(StringIO(text)), [])
    names = {item.strip() for item in header}
    return {"method", "path", "body"} <= names


def _column_csv_name(column: _Column) -> str:
    if column.side == "request":
        return f"request {column.source} {column.name}"
    if column.source == "whole":
        return "response"
    return f"response {column.name}"


def _table_csv(columns: list[_Column], fixtures: list[Fixture]) -> str:
    fieldnames = ["scenario", "status", *[_column_csv_name(column) for column in columns]]
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for fixture in fixtures:
        row = {"scenario": fixture.scenario, "status": str(fixture.status)}
        for column in columns:
            row[_column_csv_name(column)] = _csv_cell(fixture, column)
        writer.writerow(row)
    return buffer.getvalue()


def _csv_cell(fixture: Fixture, column: _Column) -> str:
    if column.kind == "json" or column.source == "whole":
        if column.source == "whole":
            value = fixture.body
        elif isinstance(fixture.body, dict):
            value = fixture.body.get(column.name)
        else:
            value = None
        if value is None:
            return ""
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _cell_value(fixture, column)


def _apply_table_csv(engine: MockEngine, method: str, path: str, text: str) -> tuple[str, int]:
    operation = _find_operation(engine.operations, method, path)
    if operation is None:
        return "That route is not in the OpenAPI file.", 0
    existing = engine.store.list_for_route(method, path)
    columns = _table_columns(operation, existing)
    known = {_column_csv_name(column): column for column in columns}
    try:
        reader = csv.DictReader(StringIO(text))
        raw_rows = list(reader)
    except csv.Error:
        return "The CSV could not be read.", 0
    fieldnames = [name.strip() for name in (reader.fieldnames or []) if name]
    if "scenario" not in fieldnames:
        return "The CSV needs a scenario column, matching the table export for this API.", 0
    by_scenario: dict[str, Fixture] = {}
    for fixture in existing:
        by_scenario.setdefault(fixture.scenario, fixture)
    pending: list[Fixture] = []
    try:
        for raw in raw_rows:
            record = {(key or "").strip(): value or "" for key, value in raw.items() if key}
            if not any(value.strip() for value in record.values()):
                continue
            scenario = record.get("scenario", "").strip() or "default"
            status_text = record.get("status", "").strip() or "200"
            status = int(status_text)
            if status < 100 or status > 599:
                return "Status must be an HTTP status code.", 0
            base = by_scenario.get(scenario)
            path_params = dict(base.path_params) if base else {}
            query = dict(base.query) if base else {}
            request = dict(base.request) if base else {}
            mapped = [_column_for_header(header, known) for header in record if header not in {"scenario", "status"}]
            for header, column in zip((name for name in record if name not in {"scenario", "status"}), mapped, strict=True):
                if column is None or column.side != "request":
                    continue
                target = {"path": path_params, "query": query, "request": request}[column.source]
                text_value = record[header].strip()
                if text_value:
                    target[column.name] = text_value
                else:
                    target.pop(column.name, None)
            body = _body_from_csv(base, record, known)
            pending.append(
                Fixture(
                    method=method,
                    path_template=path,
                    status=status,
                    body=body,
                    query=_tokens(query),
                    scenario=scenario,
                    path_params=_tokens(path_params),
                    request=_tokens(request),
                )
            )
    except json.JSONDecodeError:
        return "A response JSON cell is not valid JSON.", 0
    except ValueError:
        return "Check the status and the response numbers.", 0
    if not pending:
        return "The CSV has no rows for this route.", 0
    new_keys = [match_sort_key(row.path_params, row.query, row.request, row.scenario) for row in pending]
    if len(new_keys) != len(set(new_keys)):
        return "Two rows use the same request values.", 0
    kept = set(new_keys)
    for old in existing:
        original = match_sort_key(old.path_params, old.query, old.request, old.scenario)
        if original not in kept:
            engine.store.delete(method, path, original)
    for fixture in pending:
        engine.store.put(fixture)
    return "", len(pending)


def _column_for_header(header: str, known: dict[str, _Column]) -> _Column | None:
    if header in known:
        return known[header]
    parts = header.split(" ")
    if len(parts) >= 3 and parts[0] == "request" and parts[1] in {"path", "query", "request"}:
        return _Column("request", parts[1], " ".join(parts[2:]), "text")
    if header == "response":
        return _Column("response", "whole", "body", "json")
    if len(parts) >= 2 and parts[0] == "response":
        kind = "json" if header in known and known[header].kind == "json" else "text"
        return _Column("response", "field", " ".join(parts[1:]), kind)
    return None


def _body_from_csv(base: Fixture | None, record: dict[str, str], known: dict[str, _Column]) -> Any:
    whole_name = "response"
    if whole_name in record and (whole_name not in known or known[whole_name].source == "whole"):
        text = record[whole_name].strip()
        if not text:
            return {} if base is None else base.body
        return json.loads(text)
    body: dict[str, Any] = dict(base.body) if base is not None and isinstance(base.body, dict) else {}
    for header, text in record.items():
        column = _column_for_header(header, known)
        if column is None or column.side != "response" or column.source == "whole":
            continue
        if column.kind == "json":
            if not text.strip():
                body.pop(column.name, None)
            else:
                body[column.name] = json.loads(text)
            continue
        coerced = _coerce_cell(column.kind, text)
        if coerced is None:
            body.pop(column.name, None)
        else:
            body[column.name] = coerced
    return body


@dataclass(frozen=True)
class _Column:
    side: str
    source: str
    name: str
    kind: str

    @property
    def key(self) -> str:
        return f"{self.side}__{self.source}__{self.name}"


def _table_columns(operation: Operation, fixtures: list[Fixture]) -> list[_Column]:
    columns: list[_Column] = []
    seen: set[str] = set()
    for field in match_fields(operation):
        source = {"path": "path", "query": "query", "body": "request"}.get(field.location)
        if source is None:
            continue
        column = _Column("request", source, field.name, "text")
        if column.key not in seen:
            columns.append(column)
            seen.add(column.key)
    for fixture in fixtures:
        for source, values in (("path", fixture.path_params), ("query", fixture.query), ("request", fixture.request)):
            for name in values:
                column = _Column("request", source, str(name), "text")
                if column.key not in seen:
                    columns.append(column)
                    seen.add(column.key)
    if any(not isinstance(fixture.body, dict) for fixture in fixtures):
        columns.append(_Column("response", "whole", "body", "json"))
        return columns
    values_by_name: dict[str, list[Any]] = {}
    for fixture in fixtures:
        if not isinstance(fixture.body, dict):
            continue
        for name, value in fixture.body.items():
            values_by_name.setdefault(str(name), []).append(value)
    response_columns = [
        _Column("response", "field", name, _kind_for(values))
        for name, values in values_by_name.items()
    ]
    response_columns.sort(key=lambda column: (column.kind == "json", column.name))
    if not response_columns:
        response_columns.append(_Column("response", "whole", "body", "json"))
    columns.extend(response_columns)
    return columns


def _kind_for(values: list[Any]) -> str:
    kinds: set[str] = set()
    for value in values:
        if value is None:
            continue
        if isinstance(value, bool):
            kinds.add("boolean")
        elif isinstance(value, int):
            kinds.add("integer")
        elif isinstance(value, float):
            kinds.add("number")
        elif isinstance(value, (dict, list)):
            kinds.add("json")
        else:
            kinds.add("text")
    if "json" in kinds:
        return "json"
    if kinds <= {"integer"} and kinds:
        return "integer"
    if kinds <= {"integer", "number"} and kinds:
        return "number"
    if kinds == {"boolean"}:
        return "boolean"
    return "text"


def _samples_table(
    method: str,
    path: str,
    token: str,
    columns: list[_Column],
    fixtures: list[Fixture],
    draft: dict[str, str] | None,
) -> str:
    request_columns = [column for column in columns if column.side == "request"]
    response_columns = [column for column in columns if column.side == "response"]
    labels = _column_labels(request_columns)
    request_heads = "".join(
        f"<th class=\"req\" scope=\"col\">{html.escape(labels[column.key])}</th>" for column in request_columns
    ) or "<th class=\"req\" scope=\"col\"></th>"
    response_heads = "".join(
        f"<th class=\"res{'' if index else ' res-start'}\" scope=\"col\">{html.escape(_response_label(column))}</th>"
        for index, column in enumerate(response_columns)
    ) or "<th class=\"res res-start\" scope=\"col\"></th>"
    group = (
        "<tr>"
        "<th rowspan=\"2\" scope=\"col\">Scenario</th>"
        "<th rowspan=\"2\" scope=\"col\">Status</th>"
        f"<th class=\"group req\" colspan=\"{max(len(request_columns), 1)}\" scope=\"colgroup\">Request</th>"
        f"<th class=\"group res res-start\" colspan=\"{max(len(response_columns), 1)}\" scope=\"colgroup\">Response</th>"
        "<th rowspan=\"2\" scope=\"col\">Delete</th>"
        "</tr>"
        f"<tr>{request_heads}{response_heads}</tr>"
    )
    row_count = len(fixtures) + 1
    if draft and draft.get("row_count", "").isdigit():
        row_count = int(draft["row_count"])
    body_rows = []
    for index in range(row_count):
        fixture = fixtures[index] if draft is None and index < len(fixtures) else None
        is_new = fixture is None
        if draft is not None:
            is_new = draft.get(f"r{index}__new") == "1"
        body_rows.append("<tr>" + _sample_cells(index, columns, fixture, draft, is_new=is_new) + "</tr>")
    return f"""
    <form method="post" action="/admin/route">
      <input type="hidden" name="token" value="{html.escape(token)}">
      <input type="hidden" name="method" value="{html.escape(method)}">
      <input type="hidden" name="path" value="{html.escape(path)}">
      <input type="hidden" name="action" value="save">
      <input type="hidden" name="row_count" value="{row_count}">
      <div class="wrap grid-scroll"><table class="grid">
        <thead>{group}</thead>
        <tbody>{''.join(body_rows)}</tbody>
      </table></div>
      <p><button type="submit">Save</button></p>
    </form>
    """


def _column_labels(columns: list[_Column]) -> dict[str, str]:
    counts: dict[str, int] = {}
    for column in columns:
        counts[column.name] = counts.get(column.name, 0) + 1
    labels = {}
    for column in columns:
        if counts[column.name] > 1:
            labels[column.key] = f"{column.source} {column.name}"
        else:
            labels[column.key] = column.name
    return labels


def _response_label(column: _Column) -> str:
    if column.source == "whole":
        return "JSON"
    return column.name


def _sample_cells(
    index: int,
    columns: list[_Column],
    fixture: Fixture | None,
    draft: dict[str, str] | None,
    *,
    is_new: bool,
) -> str:
    scenario = ""
    status = "200"
    original = ""
    if fixture is not None:
        scenario = fixture.scenario
        status = str(fixture.status)
        original = match_sort_key(fixture.path_params, fixture.query, fixture.request, fixture.scenario)
    if draft is not None:
        scenario = draft.get(f"r{index}__scenario", scenario)
        status = draft.get(f"r{index}__status", status)
        original = draft.get(f"r{index}__original", original)
    new_flag = "<input type=\"hidden\" name=\"r%s__new\" value=\"1\">" % index if is_new else ""
    delete = ""
    if not is_new:
        delete = f"<input type=\"checkbox\" name=\"r{index}__delete\" value=\"1\" aria-label=\"Delete {html.escape(scenario or 'row')}\">"
    cells = [
        f"<td><input name=\"r{index}__scenario\" type=\"text\" value=\"{html.escape(scenario)}\">{new_flag}</td>",
        f"<td><input name=\"r{index}__status\" type=\"number\" value=\"{html.escape(status)}\"></td>",
    ]
    response_started = False
    for column in columns:
        value = _cell_value(fixture, column)
        if draft is not None:
            value = draft.get(f"r{index}__{column.key}", value)
        if column.side == "response" and not response_started:
            css = "res res-start"
            response_started = True
        elif column.side == "response":
            css = "res"
        else:
            css = "req"
        cells.append(f"<td class=\"{css}\">{_cell_input(index, column, value)}</td>")
    cells.append(
        f"<td class=\"tick\">{delete}<input type=\"hidden\" name=\"r{index}__original\" value=\"{html.escape(original)}\"></td>"
    )
    return "".join(cells)


def _cell_value(fixture: Fixture | None, column: _Column) -> str:
    if fixture is None:
        return ""
    if column.side == "request":
        values = {"path": fixture.path_params, "query": fixture.query, "request": fixture.request}[column.source]
        return str(values.get(column.name, ""))
    if column.source == "whole":
        if fixture.body is None:
            return ""
        return json.dumps(fixture.body, indent=2, sort_keys=True)
    if not isinstance(fixture.body, dict):
        return ""
    if column.name not in fixture.body:
        return ""
    value = fixture.body[column.name]
    if column.kind == "json":
        return json.dumps(value, indent=2, sort_keys=True)
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def _cell_input(index: int, column: _Column, value: str) -> str:
    name = html.escape(f"r{index}__{column.key}")
    if column.kind == "json":
        return f"<textarea name=\"{name}\">{html.escape(value)}</textarea>"
    return f"<input name=\"{name}\" type=\"text\" value=\"{html.escape(value)}\">"


def _save_table(engine: MockEngine, method: str, path: str, form: dict[str, str]) -> str:
    operation = _find_operation(engine.operations, method, path)
    if operation is None:
        return "That route is not in the OpenAPI file."
    fixtures = engine.store.list_for_route(method, path)
    by_key = {match_sort_key(row.path_params, row.query, row.request, row.scenario): row for row in fixtures}
    columns = _table_columns(operation, fixtures)
    try:
        row_count = int(form.get("row_count") or "0")
    except ValueError:
        return "The table could not be read."
    pending: list[tuple[Fixture, str]] = []
    removed: list[str] = []
    for index in range(row_count):
        original = form.get(f"r{index}__original") or ""
        if form.get(f"r{index}__delete") == "1":
            if original:
                removed.append(original)
            continue
        is_new = form.get(f"r{index}__new") == "1"
        scenario = (form.get(f"r{index}__scenario") or "").strip()
        filled = any((form.get(f"r{index}__{column.key}") or "").strip() for column in columns)
        if is_new and not scenario and not filled:
            continue
        if not scenario:
            scenario = "new" if is_new else "default"
        try:
            status = int((form.get(f"r{index}__status") or "200").strip())
        except ValueError:
            return "Status must be an HTTP status code."
        if status < 100 or status > 599:
            return "Status must be an HTTP status code."
        path_params: dict[str, str] = {}
        query: dict[str, str] = {}
        request: dict[str, str] = {}
        for column in columns:
            if column.side != "request":
                continue
            text = (form.get(f"r{index}__{column.key}") or "").strip()
            if not text:
                continue
            target = {"path": path_params, "query": query, "request": request}[column.source]
            target[column.name] = text
        try:
            body = _response_from_row(by_key.get(original), columns, form, index)
        except json.JSONDecodeError:
            return "A response JSON cell is not valid JSON."
        except ValueError:
            return "Check the response numbers and true or false cells."
        pending.append(
            (
                Fixture(
                    method=method,
                    path_template=path,
                    status=status,
                    body=body,
                    query=_tokens(query),
                    scenario=scenario,
                    path_params=_tokens(path_params),
                    request=_tokens(request),
                ),
                original,
            )
        )
    new_keys = [match_sort_key(row.path_params, row.query, row.request, row.scenario) for row, _original in pending]
    if len(new_keys) != len(set(new_keys)):
        return "Two rows use the same request values."
    kept = set(new_keys)
    for original in removed:
        if original not in kept:
            engine.store.delete(method, path, original)
    for row, original in pending:
        if original and original not in kept:
            engine.store.delete(method, path, original)
        engine.store.put(row)
    return ""


def _response_from_row(existing: Fixture | None, columns: list[_Column], form: dict[str, str], index: int) -> Any:
    whole = next((column for column in columns if column.source == "whole"), None)
    if whole is not None:
        text = form.get(f"r{index}__{whole.key}")
        if text is None or not text.strip():
            return {} if existing is None else existing.body
        parsed = json.loads(text)
        return parsed
    body: dict[str, Any] = dict(existing.body) if existing is not None and isinstance(existing.body, dict) else {}
    for column in columns:
        if column.side != "response":
            continue
        text = form.get(f"r{index}__{column.key}")
        if text is None:
            continue
        if column.kind == "json":
            if not text.strip():
                body.pop(column.name, None)
            else:
                body[column.name] = json.loads(text)
            continue
        coerced = _coerce_cell(column.kind, text)
        if coerced is None:
            body.pop(column.name, None)
        else:
            body[column.name] = coerced
    return body


def _coerce_cell(kind: str, text: str) -> Any:
    stripped = text.strip()
    if kind == "integer":
        if not stripped:
            return None
        return int(stripped)
    if kind == "number":
        if not stripped:
            return None
        return float(stripped)
    if kind == "boolean":
        if not stripped:
            return None
        lowered = stripped.lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no"}:
            return False
        raise ValueError(stripped)
    return text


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


def _export_csv(engine: MockEngine, query: dict[str, str], token: str) -> MockResponse:
    method = (query.get("method") or "").upper()
    path = query.get("path") or ""
    if method or path:
        operation = _find_operation(engine.operations, method, path)
        if operation is None:
            return _page(404, _layout("Export", "<p>That route is not in the OpenAPI file.</p>", signed_in=True, token=token))
        fixtures = sorted(engine.store.list_for_route(method, path), key=lambda row: row.scenario)
        text = _table_csv(_table_columns(operation, fixtures), fixtures)
        filename = _csv_filename(method, path)
        headers = {
            "content-type": "text/csv; charset=utf-8",
            "content-disposition": f'attachment; filename="{filename}"',
            "cache-control": "no-store",
            "x-content-type-options": "nosniff",
        }
        return MockResponse(status=200, body=text, headers=headers, raw=True)
    else:
        fixtures = []
        for operation in engine.operations:
            fixtures.extend(engine.store.list_for_route(operation.method, operation.path_template))
        filename = "fixtures.csv"
    fixtures = sorted(fixtures, key=lambda row: (row.method, row.path_template, row.scenario))
    headers = {
        "content-type": "text/csv; charset=utf-8",
        "content-disposition": f'attachment; filename="{filename}"',
        "cache-control": "no-store",
        "x-content-type-options": "nosniff",
    }
    return MockResponse(status=200, body=fixtures_to_csv(fixtures), headers=headers, raw=True)


def _csv_filename(method: str, path: str) -> str:
    raw = f"{method}-{path}".strip("-")
    safe = "".join(char if char.isalnum() or char in "._-" else "-" for char in raw).strip("-")
    return f"{safe or 'route'}.csv"


def _save_form(engine: MockEngine, method: str, path: str, form: dict[str, str]) -> str:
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
    new_key = match_sort_key(fixture.path_params, fixture.query, fixture.request, fixture.scenario)
    if original and original != new_key:
        engine.store.delete(method, path, original)
    engine.store.put(fixture)
    return ""


def _row_form(method: str, path: str, token: str, fields: dict[str, str], error: str) -> str:
    error_html = f"<p class=\"error\" role=\"alert\">{html.escape(error)}</p>" if error else ""
    delete = ""
    if fields.get("original_key"):
        delete = "<button class=\"quiet\" type=\"submit\" name=\"action\" value=\"delete-form\">Delete</button>"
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
      <p><button type="submit" name="action" value="save-form">Save</button> {delete}</p>
    </form>
    """


def _fields_from_fixture(fixture: Fixture) -> dict[str, str]:
    return {
        "original_key": match_sort_key(fixture.path_params, fixture.query, fixture.request, fixture.scenario),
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


def _token_field(token: str) -> str:
    return f"<input type=\"hidden\" name=\"token\" value=\"{html.escape(token)}\">"


def _test_fields(token: str, client: str = "") -> str:
    return (
        _token_field(token)
        + f"<input type=\"hidden\" name=\"client\" value=\"{html.escape(client)}\">"
    )


def _webhook_preset_options(current: str, presets: tuple[tuple[str, str, str], ...] | None = None) -> str:
    current_url = str(current or "").strip()
    options = ['<option value="">Custom</option>']
    matched = False
    for _key, label, href in presets or mitigate_webhook_presets():
        selected = current_url == href
        matched = matched or selected
        attr = " selected" if selected else ""
        options.append(
            f'<option value="{html.escape(href)}"{attr}>{html.escape(label)}</option>'
        )
    if current_url and not matched:
        options[0] = '<option value="" selected>Custom</option>'
    return "".join(options)


def _layout(title: str, body: str, *, signed_in: bool, token: str = "", simulator: bool = False) -> str:
    nav = ""
    sign_out = ""
    if signed_in:
        nav = (
            "<nav>"
            "<a class=\"button test-nav\" href=\"/admin/transaction-logs\">Transaction Logs</a>"
            "<a class=\"button test-nav\" href=\"/admin/test\">InfoTrack simulator</a>"
            "<a href=\"/admin\">Routes</a>"
            "<a href=\"/admin/webhook\">Webhook</a>"
            "<a href=\"/admin/scenario\">Scenario</a>"
            "</nav>"
        )
        sign_out = (
            "<form method=\"post\" action=\"/admin/logout\">"
            f"<input type=\"hidden\" name=\"token\" value=\"{html.escape(token)}\">"
            "<button class=\"quiet\" type=\"submit\">Sign out</button></form>"
        )
    skin = " class=\"sim\"" if simulator or not signed_in else ""
    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>{PAGE_STYLE}</style>
</head>
<body{skin}>
  <header><strong>api-server</strong>{nav}{sign_out}</header>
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


def _client_key(headers: dict[str, str] | None) -> str:
    incoming = {str(key).lower(): str(value) for key, value in (headers or {}).items()}
    forwarded = (incoming.get("x-forwarded-for") or "").split(",")[0].strip()
    return forwarded or incoming.get("x-real-ip") or "local"


def _login_throttled(headers: dict[str, str] | None) -> bool:
    key = _client_key(headers)
    now = time.time()
    recent = [stamp for stamp in _LOGIN_FAILURES.get(key, []) if now - stamp < _LOGIN_WINDOW_SECONDS]
    recent.append(now)
    _LOGIN_FAILURES[key] = recent
    return len(recent) > _LOGIN_MAX_FAILURES


def _clear_login_failures(headers: dict[str, str] | None) -> None:
    _LOGIN_FAILURES.pop(_client_key(headers), None)


def _sign_session(secret: str) -> str:
    expires = int(time.time()) + SESSION_SECONDS
    payload = f"admin.{expires}.{secrets.token_hex(8)}".encode()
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
    parts = text.split(".")
    if len(parts) < 2 or parts[0] != "admin":
        return False
    try:
        expires = int(parts[1])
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
