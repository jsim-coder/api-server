# Scenario lifecycle

Header `x-api-server-run` isolates simulated orders, title versions, and events. The default run id is `default`.

## Title search versus title alert

A completed **title search** order keeps the version retrieved at submission. Activating version 2 does not rewrite that order.

A **title alert** GET returns the active version for the run so Mitigate can see the intended change after the notification.

## Operator flow

Prefer `/admin/test` (InfoTrack simulator) for the usual path: set the Mitigate webhook, reset reference data, start a session, register an alert from Mitigate, trigger a field change (mortgages, interests, caveats, or unregistered dealings), and send the webhook. See [infotrack-test.md](infotrack-test.md).

The JSON paste path remains:

1. Mitigate searches and retrieves version 1.
2. Mitigate registers a title alert.
3. Open `/admin/scenario`, enter state and title reference, paste version 2 `data` JSON.
4. Activate version 2. The new version is stored before the callback is sent.
5. Mitigate records the webhook and submits a new search.
6. The new search returns version 2. Another run with a different `x-api-server-run` is unchanged.

Portal fixture edits remain baseline templates. Do not use them as the version switch for a live run.

## Import and reset

`scripts/load-catalogue.ps1` still **replaces** national title/address/owner/lot/document fixtures with captures. Keep the previous store file or DynamoDB backup if you need rollback. Dataset pointer versioning is not implemented.
