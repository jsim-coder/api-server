# api-server

Standalone serverless **mock** of enterprise REST APIs for Mitigate integration tests.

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

Each operation has 10 sample rows and one fallback row (`scenario` `default`). A call matches a row when every value in `path_params`, `query`, and `request` equals the call. Path values such as `{orderId}`, the query string, and top-level POST JSON fields are compared. The row with the most matching values wins. Any other call returns the fallback row. Use the same CSV for DynamoDB by setting `API_SERVER_STORE=dynamodb` before `load-fixtures`.

National title, address, owner, lot/plan, and document routes load from gitignored staging captures in `openapi/infotrack-data/`, not from generated CSV. POST returns the captured `Pending` body (order id, empty `data`). GET returns the captured terminal body (`Complete`, `Error`, or still `Waiting`). Unknown requests are `501`. Set **Title order latency** on `/admin` if GET should stay `Waiting` for extra seconds or polls before that terminal body.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/load-catalogue.ps1
```

That writes capture fixtures to the on-demand DynamoDB table and replaces the old dummy title rows. Do not commit the capture files.

## AWS

HTTP API (not a custom domain). One Lambda. One on-demand DynamoDB table. Tear down when idle:

```powershell
$env:AWS_REGION = "ap-southeast-2"
powershell -ExecutionPolicy Bypass -File scripts/deploy-aws.ps1
powershell -ExecutionPolicy Bypass -File scripts/destroy-aws.ps1
```

After deploy, the printed base URL is the public enterprise-shaped host, for example:

`https://{id}.execute-api.ap-southeast-2.amazonaws.com/v1/my_route?id=x`

Adding or changing a spec requires a **redeploy** (specs are packed into the Lambda zip). Changing dummy CSV rows only needs `load-fixtures` with `API_SERVER_STORE=dynamodb`. Reloading staging captures uses `load-catalogue.ps1`.

IAM: see `docs/operations/iam-deploy.md`. `James_Dev` today can create `mitigate-*` roles; this stack uses `mitigate-api-server-test-lambda`. DynamoDB permissions must be added to the deploy user.

The admin portal is `/admin` on the API base URL. Sign in as `admin`. Set `API_SERVER_ADMIN_PASSWORD` and `API_SERVER_ADMIN_SESSION_SECRET` in the shell before deploy. Do not commit those values. The mock routes stay available without that sign-in.

## Layout

| Path | Purpose |
| --- | --- |
| `openapi/` | Drop OpenAPI 3 or Swagger 2 files |
| `src/api_server/` | Route matching, fixtures, local app, Lambda handler |
| `fixtures/templates/` | Generated CSV dummy rows |
| `fixtures/guides/` | Plain-English call guides |
| `infrastructure/http-api.yaml` | HTTP API, Lambda, DynamoDB |
| `scripts/` | Local run, CSV tools, deploy, destroy |

## Security

Do not commit `.env`, API keys, or production data. Optional `API_SERVER_KEY` requires header `x-api-key`.
