# InfoTrack simulator

The mock exposes InfoTrack-shaped title search and title-alert routes. After admin sign-in, the portal opens the **InfoTrack simulator** at `/admin/test`. **Transaction Logs** are at the top of that page, at the same heading level as the simulator, and also in the header as a peer of InfoTrack simulator (`/admin/transaction-logs`). The table and details page match Mitigate admin: When, Client ID, Company, Environment, Call, Folio, Status, Details, Duration, then Request/Response Field/Value tables.

Mitigate Test does not send `x-api-server-run`, so the session run id is `default`.

## Configure and Start Test Session

Work the first panel in order:

1. **Set Webhook** — register title-order and title-alert callback addresses once (InfoTrack-style). Presets are **Mitigate local** (`http://127.0.0.1:8000/api/webhooks/infotrack_lto/...`) and **Mitigate cloud** (the Mitigate HTTP API `execute-api` URL, not the CloudFront/cybersensible website).
2. **Reset created titles** — delete titles created from address search or unknown alerts, keep the original InfoTrack catalogue, copy that set into the session reference, and wipe simulated orders.
3. **Start Test Session** — enable simulated orders and title-change workflow. If you previously stopped, Start resumes without wiping orders. Transaction logs already record without this step.
4. **Stop test Session** — pause the simulated session. Transaction logs keep recording. Orders stay visible.
5. **clear data** — delete simulated orders, clocks, events, and the working title copy. Registered webhook URLs are kept. Hosted DynamoDB items otherwise use a 90-day TTL.

## Auto-responding title search and title alert

Shared contract `title-integration/1.0` (capability `1.0.0`) records this **enhanced** behaviour. A later **strict** profile would stop synthesising alerts; that is not enabled.

When `state` and `titleReference` match catalogue GET title data:

- Each distinct `clientReference` is a new transaction.
- Each new search or alert receives an atomically allocated **9-digit** OrderId (`100000001` onwards) for that `x-api-server-run` (Mitigate Test uses `default`). That counter skips catalogue InfoTrack OrderIds so a capture such as `2448718` is never issued as a new transaction.
- **Reset created titles** removes cloned GET title fixtures, then recopies remaining catalogue title `data` into the session reference set. Capture OrderIds stay as they were on the fixtures. The allocated 9-digit OrderId is a separate transaction number.
- The catalogue fixture OrderId and `fileUrl` file id stay on the simulated order as source mapping. Completed GET bodies keep the catalogue `fileUrl`; they are not rewritten to the allocated OrderId.
- The same `clientReference` for the same operation is idempotent and keeps the issued OrderId.
- `GET /v3/api/files/{fileId}` resolves the catalogue file id exactly. An allocated OrderId serves that same PDF only through the stored source mapping, not by stripping numeric prefixes.
- GET title vs GET titlealert must match the order type that was created; the other path is not implemented for that id.
- Completed search and alert snapshots stay as stored. Later title versions do not rewrite a completed GET body; alert `changes` are written when a change is triggered.
- `POST /v3/api/national/titles/titlealert` allocates independently of searches and echoes `subscriptionPeriod` plus `startDate` / `endDate`. Unknown folios clone a same-state catalogue title (same as unknown address search) so Test Mode can complete. If the catalogue is empty, the POST stays `501`.
- Orders created under one run id are not visible under another.

Mitigate Test/Live (not dummy local) already POSTs `title_alert_body`: `titleReference`, `clientReference`, `subscriptionPeriod`.

The simulator **Observe as backend** panel filters by client id and lists title searches and title alerts. Triggering a change webhook from a registered alert remains the next stage.

## Alert workflow

1. Mitigate (or a client) POSTs `/v3/api/national/titles`, then GETs until Complete.
2. Mitigate POSTs `/v3/api/national/titles/titlealert` and GETs until Complete (`startDate`, `endDate`, `changes`).
3. Registered alerts appear on the control panel.
4. Choose mortgages, interests, caveats, or unregistered dealings and **Trigger change**.
5. The mock appends a visible test dealing, records it on the alert GET `changes` list, creates a Complete search order with the new data, and POSTs the registered title-alert callback then the title-order callback (Mitigate HMAC when `API_SERVER_WEBHOOK_SECRET` is set).

Local Mitigate is typically:

- Title order: `http://127.0.0.1:8000/api/webhooks/infotrack_lto/v1/title/order/status`
- Title alert: `http://127.0.0.1:8000/api/webhooks/infotrack_lto/v1/title/alert/status`

Cloud Mitigate uses the same paths on the HTTP API origin (`…execute-api.ap-southeast-2.amazonaws.com/api/webhooks/infotrack_lto/...`). Override with `API_SERVER_MITIGATE_LOCAL_WEBHOOK` and `API_SERVER_MITIGATE_CLOUD_WEBHOOK` if those bases change.

## Transaction Logs

Title POSTs, completed GETs, file downloads, and outbound webhooks are listed newest first whether or not a test session is running. Waiting/Pending polls are omitted so the ledger stays readable. Open the document icon for the stored request and response fields. Secrets in headers are not shown. Clear data still wipes the log.
