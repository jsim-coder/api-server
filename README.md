# api-server

Standalone serverless **mock** of enterprise REST APIs for Mitigate integration tests. v0.10.0 is the first-pass Test backend tagged as working reliably with Mitigate v0.20.0: unknown address searches clone into dummy folios, duplicate fixtures no longer return HTTP 409, and catalogue reads are strongly consistent so title and title-alert POSTs complete. v0.8.0 adds Mitigate-format Transaction Logs (list plus request/response field tables) at the top of the admin portal, level with the InfoTrack simulator. Those logs record every InfoTrack-shaped call even when no test session is running. v0.7.0 isolates simulator orders, title changes, latency, callbacks and resets by authenticated `x-api-server-run`, and echoes `testRunId` on callbacks. v0.6.0 published the shared `title-integration/1.0` contract with Mitigate v0.17.0, allocated numeric OrderIds atomically, and mapped PDFs from catalogue file ids. v0.5.0 was tagged ready for design synchronisation with Mitigate v0.15.0. Live simulator behaviour stays **enhanced**.

It is not Mitigate. Drop OpenAPI/Swagger files in `openapi/`. One Python Lambda (and the local server) expose those routes **as written**, including `/v1/my_route?id=x&something=y`. Dummy JSON lives in DynamoDB (AWS) or `fixtures/store.json` (local).

## Run locally

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run-local.ps1
```

Open http://127.0.0.1:8765/health

The script binds **8765** by default so it sits beside Mitigate on 8000. If Windows returns `WinError 10013`, that port is reserved (often by Hyper-V/WSL) even when nothing is listening. The script then tries 8770, 8780, 18010, and 9000. To force a port: `$env:API_SERVER_PORT = 9000`.

## Add a spec

1. Copy the Swagger/OpenAPI file into `openapi/`.
2. Restart the local server.
3. `GET` the real path. You should get `501` with `no_fixture` until dummy data is loaded.
4. Generate a CSV of contrived rows and a plain-English call guide:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/generate-template.ps1
```

This writes `fixtures/templates/<spec>.csv` and `fixtures/guides/<spec>.md`. The guide has browser links for GET and Postman bodies for POST. Re-running the generator replaces both files.

5. Load the CSV (local file store by default):

```powershell
powershell -ExecutionPolicy Bypass -File scripts/load-fixtures.ps1 fixtures/templates/infotrack_lto.csv
```

Each operation has 10 sample rows and one fallback row (`scenario` `default`). A call matches a row when every nested value in `path_params`, `query`, and `request` is satisfied by the call. `clientReference` is ignored. The row with the most constraints wins; a tie picks a stable fixture instead of HTTP 409. An empty request is a wildcard. Use the same CSV for DynamoDB by setting `API_SERVER_STORE=dynamodb` before `load-fixtures`.

National title, address, owner, lot/plan, and document routes load from gitignored staging captures in `openapi/infotrack-data/`, not from generated CSV. Captured bodies are templates: POST returns a **new 9-digit** order id (atomic, skipping catalogue InfoTrack numbers) and the caller’s `clientReference`. Capture OrderIds stay on the reference set; **Reset reference data** recopies title `data` only. GET of a search id returns the pinned snapshot. GET of a titlealert id returns a `TitleAlertResponse` (`startDate`, `endDate`, `changes`). A later title version is added as a change row, not as a search payload. `POST /v3/api/national/titles/titlealert` still succeeds without a capture fixture. Unknown other requests are `501`. Set **Title order latency** on `/admin` if GET should stay `Waiting` for extra seconds or polls. Sign in at `/admin` and you land on the **InfoTrack simulator** (`/admin/test`). **Transaction Logs** sit at the top of that page (and in the header next to the simulator) in the same table and details format as Mitigate admin. `/admin/scenario` still accepts pasted version-2 JSON. Send `x-api-server-run` to isolate concurrent tests. See [support matrix](docs/operations/support-matrix.md), [URLs and auth](docs/operations/url-and-auth.md), [InfoTrack simulator](docs/operations/infotrack-test.md), and [scenarios](docs/operations/scenarios.md).

```powershell
powershell -ExecutionPolicy Bypass -File scripts/load-catalogue.ps1
```

That writes capture fixtures to the on-demand DynamoDB table and replaces the old dummy title rows. Do not commit the capture files.

Title-search PDFs live in `fixtures/title-files/{fileId}.pdf`. Local GETs `/v3/api/files/{fileId}` read the disk. Hosted Test serves the same bytes from Dynamo after:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/load-title-files.ps1
```

The path id in `fileUrl` is the file id. POST `orderId` values from the download plan are stored as aliases.

## AWS

HTTP API (not a custom domain). One Lambda. One on-demand DynamoDB table. Tear down when idle:

```powershell
$env:AWS_REGION = "ap-southeast-2"
powershell -ExecutionPolicy Bypass -File scripts/deploy-aws.ps1
powershell -ExecutionPolicy Bypass -File scripts/destroy-aws.ps1
```

After deploy, the printed base URL is the public origin (no `/service/au-api` unless the client adds it):

`https://{id}.execute-api.ap-southeast-2.amazonaws.com/v3/api/national/titles`

Adding or changing a spec requires a **redeploy** (specs are packed into the Lambda zip; capture JSON is not). Changing dummy CSV rows only needs `load-fixtures` with `API_SERVER_STORE=dynamodb`. Reloading staging captures uses `load-catalogue.ps1`. Hosted callbacks need `API_SERVER_WEBHOOK_ALLOWLIST` and, for Mitigate HMAC, `API_SERVER_WEBHOOK_SECRET`.

IAM: see `docs/operations/iam-deploy.md`. `James_Dev` today can create `mitigate-*` roles; this stack uses `mitigate-api-server-test-lambda`. DynamoDB permissions must be added to the deploy user.

The admin portal is `/admin` on the API base URL. Sign in as `admin` and the first page is the **InfoTrack simulator** at `/admin/test`, with **Transaction Logs** at the top of that page and in the header beside the simulator. **Webhook** still registers the title-order and title-alert callback addresses once (InfoTrack-style) and can POST those notifications. Set `API_SERVER_ADMIN_PASSWORD` and `API_SERVER_ADMIN_SESSION_SECRET` in the shell before deploy. Do not commit those values. The mock routes stay available without that sign-in.

## Layout

| Path | Purpose |
| --- | --- |
| `openapi/` | Drop OpenAPI 3 or Swagger 2 files |
| `src/api_server/` | Route matching, fixtures, local app, Lambda handler |
| `fixtures/templates/` | Generated CSV dummy rows |
| `fixtures/guides/` | Plain-English call guides |
| `fixtures/title-files/` | Captured title-search PDFs for `GET /v3/api/files/{fileId}` |
| `infrastructure/http-api.yaml` | HTTP API, Lambda, DynamoDB |
| `scripts/` | Local run, CSV tools, deploy, destroy |

## Security

Do not commit `.env`, API keys, or production data. Local file mode may omit `API_SERVER_KEY`. Hosted mode fails closed: deploy and runtime require a test-client key (`x-api-key` or `Authorization: ApiKey`). Hosted callbacks must be HTTPS hosts on the allow-list. Deploy errors do not print parameter values. The Lambda zip packs only top-level `openapi/*.{json,yaml,yml}` files.
