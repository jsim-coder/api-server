# Title integration contract 1.0

Shared Mitigate and api-server contract for title search, title alert, PDFs and callbacks. Capability version `1.0.0`.

This folder is documentation and fixtures only for payload shape. Mitigate runtime sequencing is `alert_then_search_wait_ack`. api-server still uses **enhanced** simulator behaviour.

## Identifiers

See `identifiers.json`. A portfolio title, workflow, provider transaction, subscription, title version, document, alert event, delivery attempt and annotation have different lifecycles and must not share one record.

`clientReference` is the immutable transaction id and is persisted before a paid POST. Provider `orderId` is looked up by provider, environment, order type and authenticated Test-run id (`x-api-server-run` / callback `testRunId`). That header is never sent to InfoTrack. The PDF `fileId` is taken from completed `fileUrl` and is not assumed to equal the search `orderId`.

## Callbacks

Minimal payloads are in `callbacks/`. Order-complete and title-alert notifications share TitlesApi.OrderCompleted. The webhook body is a completion signal (`orderId`, `clientReference`, `href`); it does not include title `data` or `changes`. Mitigate GETs `/v3/api/national/titles/{orderId}` or `/v3/api/national/titles/titlealert/{orderId}` from `href`. Alert acknowledgement GET has `data.startDate` / `data.endDate` and an empty `changes` list. Alert change GET requires a non-empty `changes` list with a provider identifier or dealing number.

## Sequencing

Default combined sequencing: persist the parent workflow, POST titlealert, GET until registration is acknowledged, persist the subscription, then POST title search, GET JSON, download the PDF from `fileUrl`, and only then show green Ordered plus Monitored.

Search-only workflows skip the alert POST. Partial success and acceptance-unknown are stored on the workflow; uncertain paid POSTs are not retried.

JSON success without a stored PDF is not green Ordered (`pdf_pending`).
