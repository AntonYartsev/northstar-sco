# CrunchCo ingestion

Follow the [clean-clone installation guide](../release/review-stage/INSTALL.md#full-install-from-a-clean-clone) for the supported full load. The loader validates the pinned dataset, checks the SCO version, and reconciles each batch with a private receipt and independent SQL counts.

For a read-only preflight after setup, add `--preflight-only` to the ingestion command and omit `--apply`. To recover an interrupted load, reuse the original receipt directory and batch size. Resolve an ambiguous batch outcome before retrying.

See the [SCO Data API reference](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_data) for the data interface.
