# ADR-0004 InfoTrack webhook registration

## Status

Accepted

## Context

InfoTrack’s LTO notes say a partner callback URL is registered once, then InfoTrack POSTs an order-notification body when a title order completes. Title alerts generate a notification when a change is identified. There is no per-order register call in `infotrack_lto.json`.

The mock already stored a single URL on `/admin/webhook`. Operators need the same one-off model for both title orders and title alerts, plus functions that fire those callbacks.

## Decision

- `/admin/webhook` and `/admin/test` register two URLs: title order (`/v1/title/order/status`) and title alert (`/v1/title/alert/status`).
- `title_order_notification` and `title_alert_notification` build the InfoTrack-shaped bodies. Title-alert notifications set `href` to `/v3/api/national/titles/titlealert/{orderId}` and include `data` (`startDate`, `endDate`, `changes`).
- Send title / send title-alert POST those bodies to the registered URL. Trigger-change sends the title-alert callback, then the title-order callback for the new search.
- HMAC remains Mitigate’s `x-mitigate-signature` profile.

## Consequences

Mitigate must accept both webhook paths. Hosted allow-list and HTTPS rules still apply.
