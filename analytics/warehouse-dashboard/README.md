# Native warehouse dashboard candidate

Read-only candidate for Workbench dashboard config v1, using installed SCO cube catalog and existing HRSupplierOnTime definition. All measures and level identities resolved against native compiled XData. Five tiles. Not imported, deployed or populated. No extra cube is justified yet.

Important semantics:
- Native inventory aging uses 7 days, NOT the 21-day FEFO exclusion rule. The contest clock is Dec 11, while native getDaysBefore may use runtime clock; prove its evaluation time before labeling a snapshot.
- Native sales-order committed delivery status uses a 24h tolerance and helper-derived latest delivery. Do not substitute this for strict overdue open orders until independent snapshot tests match.
- Line value is gross source order value, not recognized revenue. Verify single currency and product grouping and line/header reconciliation before showing aggregated monetary results.
- Supplier KPI uses the already-qualified definition; Anton's full Mac instance passed canonical comparison (issue #7, 994/1667, six groups); the Windows lab differs. Dashboard import/readback and visible behavior remain untested. Issue status is native; do not fabricate alerts.
- Anton's expiry and humidity/action endpoints remain separate. No duplicate implementation.

Gate: authenticate against an authorized populated SCO target, compare native cube counts/values with pinned independent source, verify date/clock, create and read back dashboard through supported Workbench path, and test the visible UI. Use data availability and explicit status, not an offline substitute.
