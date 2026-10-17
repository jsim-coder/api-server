# ADR-0002 Immutable LTO catalogue

## Context

Mitigate’s Test (black-box) environment should return the same ten working titles as Dummy Data / `lto-samples.json`, without waiting on InfoTrack staging. CSV-generated fixtures used placeholder `data` and a default fallback, so GET polling did not complete and unknown titles could invent an Error row.

## Decision

- Keep an immutable catalogue at `fixtures/catalogue/lto-samples.json` (copy of Mitigate’s sample titles).
- Load it with `scripts/load-catalogue.ps1` into the file store or DynamoDB. The loader **replaces** `POST /v3/api/national/titles`, `GET /v3/api/national/titles/{orderId}`, and matching title-alert rows.
- POST and GET both return `status: Complete` plus the full search `data` document. Matching is by state, title reference, and title type. Client reference is not part of the match, so Mitigate-generated references still hit the catalogue.
- Unknown titles return `501 no_fixture`. The catalogue is not mutated by orders.

## Consequences

- Changing dummy CSV rows no longer covers the national title create/get paths after a catalogue load.
- Hosted Test mode needs `API_SERVER_STORE=dynamodb` and a catalogue load after deploy.
