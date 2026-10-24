# ADR-0005 Title integration contract

## Status

Accepted

## Context

Mitigate and this mock need a shared, versioned description of title search, title alert, PDFs and callbacks without changing current Test traffic.

## Decision

- Publish the same `title-integration/1.0` fixtures as Mitigate under `docs/contracts/title-integration/v1/`.
- `GET /health` remains available without an API key and now also reports `capability_version` `1.0.0` and `simulator_mode` `enhanced`.
- Current simulator behaviour stays enhanced: catalogue folios still synthesise titlealert; constructed OrderIds may still alias the original PDF file. Strict mode is documented only.
- Callback fixtures match the existing title-order and title-alert notification shapes (`orderId`, `orderStatus`, `clientReference`, `href`; alert `data.startDate` / `endDate` / `changes`).

## Consequences

Switching to strict mode is a later, explicit change. Existing Test orders keep working.
