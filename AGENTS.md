# api-server agent instructions

api-server is a **standalone** serverless mock of enterprise REST APIs. It is complementary to Mitigate. Do not put Mitigate UI or Cognito into this repository.

## Source of truth

- OpenAPI/Swagger files in `openapi/` define public routes.
- Dummy responses come from the fixture store (local JSON file or DynamoDB), not from invented product behaviour.
- Working rules live in `.cursor/rules/`.

## Architecture (do not change without an explicit request)

- One Python Lambda for all routes.
- API Gateway **HTTP API** (REST-style paths, not Amazon REST API v1).
- Public URLs look like `/v1/my_route?id=x&something=y`.
- CORS for local Mitigate and `https://cybersensible.com`.
- No custom domain in ideation.

## Before changing code

1. Inspect this repository (not Mitigate) unless the user asked to change Mitigate.
2. Keep the change small. Do not add a Lambda per operation.
3. Do not add secrets or production data.

## After changing code

1. Run `pytest`.
2. Note residual risk (IAM, specs packed into the Lambda zip).
