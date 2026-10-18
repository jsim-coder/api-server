# Local and hosted URLs and authentication

## Mock API

| Mode | Base URL | Auth |
| --- | --- | --- |
| Local | `http://127.0.0.1:8765` | Optional `API_SERVER_KEY` as `x-api-key`, `Authorization: ApiKey`, or `Bearer` |
| Hosted | HTTP API origin from CloudFormation `ApiUrl` | Required test-client key from `API_SERVER_KEY` (`x-api-key` or `Authorization: ApiKey`) |

Point Mitigate at the origin. Paths are `/v3/api/national/titles`. Clients that always prefix `/service/au-api` also work; that prefix is stripped. Other OpenAPI `servers` URLs are not prepended.

Isolation: send `x-api-server-run` to keep concurrent tests apart.

## Admin portal

`/admin` requires `API_SERVER_ADMIN_PASSWORD` and a session secret of at least 32 characters. Sign in as `admin`. Cookies are HttpOnly, SameSite=Strict, Path=/admin. Hosted mode (DynamoDB store or `API_SERVER_HOSTED=true`) sets Secure.

## Callbacks

| Mode | Policy |
| --- | --- |
| Local | HTTP or HTTPS, except link-local metadata hosts |
| Hosted | HTTPS only, hostname on `API_SERVER_WEBHOOK_ALLOWLIST`, resolved addresses must not be private |

Signing when `API_SERVER_WEBHOOK_SECRET` is set:

- Header: `x-mitigate-signature`
- Algorithm: HMAC-SHA-256 of the raw JSON body
- Value: `sha256=` plus hex digest
- Redirects are disabled
- Timeout: 3 seconds

This matches Mitigate’s verifier. It is not InfoTrack’s production webhook scheme. Manual resend is the Webhook page Send button.
