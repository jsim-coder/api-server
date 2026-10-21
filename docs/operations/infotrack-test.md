# InfoTrack Test control panel

The mock exposes InfoTrack-shaped title search and title-alert routes. The **InfoTrack Test** control panel at `/admin/test` is the operator surface for a long-lived working copy of catalogue data.

Mitigate Test does not send `x-api-server-run`, so the session run id is `default`.

## Session

1. Sign in to `/admin` as `admin`.
2. Use **InfoTrack Test** in the header.
3. **Start test session** copies current GET title `data` from the catalogue into the session reference set, then seeds version 1.
4. The session stays until **Clear session**. Hosted DynamoDB items use a 90-day TTL, refreshed when the session is saved.
5. **Reset to reference data** deletes simulated orders, clocks, events, and later title versions, then restores version 1 from the reference copy. Catalogue fixtures are not rewritten.

## Alert workflow

1. Mitigate (or a client) POSTs `/v3/api/national/titles`, then GETs until Complete.
2. Mitigate POSTs `/v3/api/national/titles/titlealert` and GETs until Complete (`startDate`, `endDate`, `changes`).
3. Registered alerts appear on the control panel.
4. Choose mortgages, interests, caveats, or unregistered dealings and **Trigger change**.
5. The mock appends a visible test dealing, records it on the alert GET `changes` list, creates a Complete search order with the new data, and POSTs the saved webhook URL (Mitigate HMAC when `API_SERVER_WEBHOOK_SECRET` is set).

Save the callback URL on the same page. Local Mitigate is typically `http://127.0.0.1:8000/api/webhooks/infotrack_lto/v1/title/order/status`.

## Interactions

While the session is enabled, title POSTs and completed GETs are listed on the panel. Waiting/Pending polls are omitted so the ledger stays readable.
