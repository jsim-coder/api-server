# ADR-0004 InfoTrack webhook registration

## Status

Accepted (revised 2026-10-28)

## Context

InfoTrack delivers title-order completions and title-alert notifications on one TitlesApi.OrderCompleted topic, so they cannot be split across two URLs. The callback is HMAC-SHA256 of the raw body in `X-InfoTrack-Webhook-Signature` (hex, no `sha256=` prefix; comma-separated during key rotation). There is no per-order register call in `infotrack_lto.json`.

## Decision

- `/admin/webhook` and `/admin/test` register one URL: `{base}/v1/title/order/status` (Mitigate public path `/api/webhooks/v1/title/order/status`).
- `title_order_notification` and `title_alert_notification` share the OrderCompleted body (`orderId`, `clientReference`, `href`). Alert notifications set `href` to `/v3/api/national/titles/titlealert/{orderId}` and do not include `data.changes`. Mitigate GETs that href for the populated `changes` array.
- Send title / send title-alert POST the same registered URL. Trigger-change still POSTs the title-alert notification, then the title-order notification for the new search.
- HMAC uses `X-InfoTrack-Webhook-Signature` with hex SHA-256 of the raw body when `API_SERVER_WEBHOOK_SECRET` is set.

## Consequences

Mitigate accepts one OrderCompleted path. Hosted allow-list and HTTPS rules still apply.
