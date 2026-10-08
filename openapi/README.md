# OpenAPI drop folder

Put OpenAPI 3 or Swagger 2 files here (`.yaml`, `.yml`, or `.json`).

The mock server exposes those paths **as written**, including `/v1/...` and query strings such as `/v1/my_route?id=x&something=y`.

After adding a spec:

1. Run locally and confirm `GET /health`.
2. Generate the CSV and the call guide (see the root README).
3. Use a URL from the guide. The matching CSV row is the response.
4. Load the CSV.
5. Redeploy to AWS so the new spec is packed into the Lambda zip.
