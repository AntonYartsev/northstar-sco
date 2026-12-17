# Portable ingestion preparation

This tool prepares canonical SCO JSON from the pinned contest dataset without contacting SCO. It uses Python's standard library `csv` parser (quote-aware) and the semantic aliases reconciled in `research/sco-capability-census/DATA_MODEL_AND_INGESTION.md`. It checks the recorded SHA-256, headers and row counts of **all 17** source files, unique identities for mapped entities, required fields, recorded model property names/types/lengths, source relationships, shipment/order-line consistency, decimal/date/Boolean syntax and coordinate bounds. InventoryThreshold maps quantity limits and the explicit inferred unit Each, per issue #8; negative or inverted limits are rejected. The assumption is preserved in each threshold record's provenance. Product `ImageUrl` and SalesOrder `Type` are retained in provenance.

Acquire the source revision described by `research/sco-capability-census/dataset-manifest.json`, then:

```sh
python ingestion/portable.py /path/to/sc-developer-contest-setup/dataset --output /tmp/holidayrush-mapped.json
python -m unittest discover -s ingestion -p 'test_*.py' -v
```

Generated output can be large; it includes source IDs, the mapped JSON body and fields retained outside the canonical model. Dates are converted to timezone-free ISO 8601, interpreted as UTC by documented SCO behavior, but actual non-Location date ingestion is **not runtime-qualified**. Numeric values are serialized as JSON numbers using `Decimal`, without binary floating-point conversion. Empty optional values are omitted, never filled with zero. Any source hash difference or unknown header fails closed. The installed-model export is an observation from an isolated SCO CE build; verify model revision and runtime behavior before use elsewhere.

`reconcile_batch` is an explicit adapter protocol; the operator-run HTTP/SQL candidate is described below. An authorized adapter must use timeouts, interpret only HTTP 404 as absent, propagate failed/ambiguous operations, independently query the same target through SQL, and implement resource guards. The caller must provide exact source and target identity, a bounded batch (at most 100), and an explicit write flag. Before an attempted POST the receipt is atomically updated to `POST_STARTED`; a crash or ambiguous response blocks automatic resume. Existing records are skipped only when all submitted fields match through both the API and independent SQL; conflicts stop. Resumed successful rows are rechecked. Receipt files and mapped output may contain operational values; treat them as data, not credentials.

The adapter protocol and mock tests do **not** qualify live ingestion, rollback, idempotency, retries, or duplicate UID behavior. No live writes, package installation, or runtime deployment are authorized by the existence of this utility.


## Native adapter candidate (operator-run)

**Start with [E1-QUICKSTART.md](E1-QUICKSTART.md).** All 17 installed collection GET/POST and UID GET routes and SQL tables verified read-only; no authenticated HTTP pilot yet. Hidden local terminal prompt, stable full batches and independent SQL absence check implemented.

The source mapper now also populates actualTimeOfArrival from DeliveryDate for the inbound/outbound cubes, retaining deliveredDateTime and documenting that the snapshot supplies only one actual timestamp. All 17 files map; no rows deferred.

The adapter in live.py implements the documented SCO Data API and independent Atelier SELECT readback, using explicit operator-supplied environment credentials (HR_SCO_USER and HR_SCO_PASSWORD; do not put secrets in source, shell history or receipts). Run from a clean clone after official setup and acquiring the pinned dataset.

    python ingestion/live.py /path/to/dataset --origin http://127.0.0.1:52774 --target-id http://127.0.0.1:52774/SC/1.7.3 --receipts /private/receipts --prompt-credentials --entity carriers --max-rows 3

Without --apply this is a read-only reconciliation. Add --apply only against an approved isolated target, after checking target container/port identity and the baseline. The script guards origin, namespace and backend version, checks collection and SQL access, then uses 1..100-record batches. It does not create, configure, restart or remove containers. For a full run, omit --entity and explicitly set --max-rows 30938; preserve the batch size and receipts across resume. Stop on any conflict or ambiguous POST. Do not run two loaders concurrently. No PUT, DELETE or automatic retry. HTTP route and independent SQL shape are source/documentation-backed and mock-tested; the new adapter itself is not yet qualified against the live stack. Native bulk upload remains a separate efficiency qualification; no bulk write is attempted here.

Official API: https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_data
