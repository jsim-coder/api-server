# ADR-0003: InfoTrack test session overlay

## Status

Accepted

## Context

The mock already synthesises title-alert orders and can activate a pasted version-2 title body. Operators need a durable test environment: copy catalogue titles into a working set, keep that set for weeks, watch client calls, mutate a registered-alert title, fire Mitigate’s webhook, and reset without editing the immutable catalogue.

## Decision

- Catalogue fixtures remain templates (ADR-0002).
- An explicit test session on run `default` stores a reference copy of GET title `data`, simulated orders, versions, and events.
- Session items use a 90-day DynamoDB TTL, cleared only by reset/end or expiry.
- Triggering an alert mutates mortgages, interests, caveats, or unregistered dealings, then creates a new Complete search order so Mitigate’s webhook fetch is not pinned to the original search snapshot.
- `/admin/test` is the control panel; `/admin/scenario` remains for pasted JSON.

## Consequences

Mitigate Test and the hosted mock share the `default` run. Resetting the session drops in-flight mock orders for that run. Concurrent isolation still uses `x-api-server-run`.
