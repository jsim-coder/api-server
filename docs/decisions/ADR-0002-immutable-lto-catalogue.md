# ADR-0002 Immutable LTO catalogue

## Context

Mitigate’s Test (black-box) environment should replay captured InfoTrack exchanges without waiting on staging. Generated CSV rows used placeholder `data` and a default fallback, so polling did not complete and unknown titles could invent an Error row.

## Decision

- Treat capture JSON under `openapi/infotrack-data/` (gitignored) as **baseline evidence** for national title, address, owner, lot/plan, and document routes. Load with `scripts/load-catalogue.ps1`.
- Keep `fixtures/catalogue/lto-samples.json` as a fallback document for unit tests and offline copies. The loader uses captures when present.
- Matching uses nested request structure. `clientReference` is ignored so Mitigate-generated references still hit the template. Ambiguous equal matches return 409.
- Captured POST/GET bodies are **templates**. Each live POST mints a simulated order: new `orderId`, incoming `clientReference`, pinned title version, and run id (`x-api-server-run` or `default`).
- Search orders keep that snapshot. Title-alert GET overlays the active title version for the run. Activating version 2 does not rewrite a completed search.
- Unknown title **search** still returns `501 no_fixture`. Unknown address searches and unknown title **alerts** clone a same-state catalogue title so Test Mode can complete. **Reset created titles** removes those clones and leaves the InfoTrack catalogue. Portal edits change stored templates; they are not a substitute for the scenario layer.
- The mock is origin-based (`/v3/api/...`) with an explicit `/service/au-api` alias. Compatibility payloads (Pending/Waiting fields, JSON file stand-ins) are documented, not schema-validated.

## Consequences

- Changing dummy CSV rows no longer covers national title create/get paths after a catalogue load.
- Hosted Test mode needs `API_SERVER_STORE=dynamodb` and a catalogue load after deploy.
- Reloading captures still replaces those routes in place. Keep a backup if rollback is required; a dataset pointer is not implemented yet.
- GET by a captured historical order id is only a template lookup. Mitigate should use the simulated id from POST.
