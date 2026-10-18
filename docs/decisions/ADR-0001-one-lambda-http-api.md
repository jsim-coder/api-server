# ADR-0001 One Lambda behind HTTP API

## Status

Accepted for ideation.

## Context

api-server must look like an enterprise REST API (`/v1/my_route?id=x`) at low cost, with OpenAPI files dropped in a directory.

## Decision

- Amazon API Gateway **HTTP API** (v2), not REST API (v1).
- One Python Lambda matches OpenAPI operations and returns DynamoDB (or local file) fixtures.
- CORS configured on the HTTP API for local Mitigate and cybersensible.com.
- No custom domain. Destroy the stack when unused.

## Consequences

- Specs are packed into the Lambda zip; adding a spec requires redeploy.
- Dummy data can be updated with the CSV loader without a code deploy. National title Test data is capture templates plus per-run simulated orders (see ADR-0002). Keep a single Lambda for this low-volume mock. Optional SQS callback delivery is not required yet.
- `James_Dev` needs DynamoDB deploy permissions in addition to the Mitigate IAM policy.
