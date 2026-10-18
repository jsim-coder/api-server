# Operation support matrix

| Area | Behaviour | Mode |
| --- | --- | --- |
| Route discovery | OpenAPI 3 paths and Swagger 2 `basePath` | Contract |
| `/service/au-api` prefix | Explicit compatibility alias; stripped before matching. Origin-only mock URLs remain the default. | Compatibility |
| Request matching | Nested subset match. `clientReference` is ignored. Equal best matches return HTTP 409. | Contract |
| Simulated orders | Fresh numeric `orderId`, echoed `clientReference`, pinned title version, optional `x-api-server-run` | Compatibility |
| Title search GET | Returns the snapshot from the original search | Compatibility |
| Title alert GET | Overlays the active title version for that run | Compatibility |
| Async latency | Optional Waiting/Pending overlay; not in the AsyncOrderResponse schema | Compatibility |
| Files | JSON stand-in for PDF file operations | Known deviation |
| Webhooks | Mitigate HMAC `x-mitigate-signature` (`sha256=` + hex). Not InfoTrack production auth. | Compatibility |
| Capture import | Failed POST without order id is kept. Transport status `0` becomes `502`. Terminal GET is the ranked Complete/Error body. Chronological replay is not the default. | Compatibility |

Use **captured compatibility** for Mitigate Test. A strict schema validator is not enabled. Chronological GET replay, an SQS callback worker, and CloudWatch budget/alarms are deferred: the current Mitigate path uses simulated orders, in-request 3s callbacks, and 14-day log retention.
