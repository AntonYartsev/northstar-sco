# Pegging / action queue prototype

Lists late inbound supply (supply-shipment lines) and the open sales orders each one puts at risk.
Read-only over `SC_Data.*`; no persistent classes. Netting runs in Embedded Python (`HR.PeggingAPI:Compute`).

## Endpoint

`GET /api/hr/v1/actions?asOf=<YYYY-MM-DD[ HH:MM:SS]>&shiftDays=<0..30>` (basic auth, web app `/api/hr/v1`).
Defaults: `asOf=2026-12-11 00:00:00`, `shiftDays=0`. Bad params -> 400, no auth -> 401.
Response: `{asOf, shiftDays, summary{lateLines, impactedLines, ordersAtRisk, valueAtRisk}, actions[]}`,
actions sorted by `valueAtRisk` desc, then `id` (`late-inbound:<shipmentLineUid>`).

## Algorithm (T = asOf, S = shiftDays)

1. Demand: lines of OPEN/PARTIALSHIP sales orders, qty minus shipped (`SalesShipmentLine.salesOrderLineId`
   links, all shipments summed); skip remaining <= 0. Need date = `SalesOrder.requestedShipDate`. Explode via BOM (`isAlternate=0`).
2. On hand per part: `ProductInventory.quantity > 0` and `expirationDate >= T + 21 days`.
3. Inbound: (a) lines of SHIPPED supply shipments, committed = shipment `committedTimeOfArrival`,
   expected = `estimatedTimeOfArrival` (+S days if late); (b) open/partial PO lines minus qty on any supply
   shipment line, committed = expected = PO `requestedDeliveryDate`.
4. Netting twice (committed dates, expected dates). Per part, demand sorted by (need date, SO uid, line uid):
   covered if onHand + inbound(date <= need) - already allocated >= required; then allocate, else the line is short.
5. Impacted SO line = short in the expected run, not short in the committed run.
6. One action per late shipment line. An impacted line is pegged to it if its part is short in the expected run
   and `committedDate <= need date < expectedDate`.

Notes: **late = shipment ETA > shipment committed date** (PO has no committed date in CrunchCo). Dates are compared
at day granularity. Summary counts distinct impacted lines/orders over all actions.

Semantics and preconditions:

- **No partial reservation.** A line that cannot be fully covered reserves nothing; its stock stays free for later
  lines. Lines that are covered keep their reservation, so other orders proceed on unreserved stock.
- **Lot eligibility is fixed at asOf** (`expirationDate >= asOf + 21 days`), not re-evaluated at each demand date.
- **`value` is the original SO line value**, not the value of the remaining (unshipped) quantity.
- **Pegging is an association** (same part, need date inside the committed..expected window), not a proven cause.
- **Every basket must have a valid BOM** (`isAlternate=0`, every BOM row quantity finite and > 0, checked per row
  before duplicates are summed). A sales-order or forecast basket without one returns 500
  `{"error":"unmodelled basket: <id>"}` instead of a silent zero shortage. Any other failure returns 500
  `{"error":"internal error, see server log"}`; details go to the IRIS application error log.

## Install and check

```sh
sh pegging/install.sh        # prints "installed"; idempotent
python3 pegging/check.py /path/to/sc-developer-contest-setup/dataset   # ALL PASS, exit 0
curl -s -u superuser:SYS 'http://localhost:52773/api/hr/v1/actions?shiftDays=3' | python3 -m json.tool | head
```

`check.py` re-implements the algorithm from the CSVs and compares action ids, impacted lines per action, summary,
per-action value, ordering; also checks 400/401 and `lateLines`. Env: `SCO_URL`, `SCO_USER`, `SCO_PASS`.

## Real numbers (CrunchCo, local SCO CE 2026.1-1.7.3)

| asOf | shiftDays | lateLines | impactedLines | ordersAtRisk | valueAtRisk |
|---|---|---|---|---|---|
| 2026-12-11 | 0 | 45 | 0 | 0 | 0.0 |
| 2026-12-11 | 3 | 45 | 0 | 0 | 0.0 |
| 2026-12-30 | 30 | 45 | 4 | 4 | 174.96 |

At the default asOf no sales line is short even in the expected run, so nothing is impacted; the 2026-12-30 row
(fewer eligible lots) is included so the pegging path is exercised by `check.py`.

## Scenario: supplier delay vs forecast coverage

`GET /api/hr/v1/scenario?asOf=&shiftDays=&supplierId=` (`shiftDays` 0..30, default 3; unknown `supplierId` -> 404).
With `supplierId`: `{asOf, supplierId, shiftDays, base, scenario, delta, weeks[], firmOrdersAtRisk, partsAffected}`;
`weeks` lists only forecast buckets with `extraShort > 0`. Without it: `{asOf, shiftDays, suppliers[]}` (every supplier,
`delta` + `firmOrdersAtRisk`, sorted by `delta.missedWeekValue` desc). Field names keep `missedWeek*` for compatibility;
the human label is **missed week-start target**. `GET /actions` is unchanged.

1. Inbound = same set as /actions step 3, dated by ETA (no late shift) / PO `requestedDeliveryDate`.
   Scenario: every inbound item of supplier X moves +N days. Base: no move. On hand and firm SO demand as in /actions.
2. Forecast buckets: `DemandPlan` rows with `StartDate + timeFrameDays > asOf`; remainder = quantity minus remaining
   SO basket qty of that basket with need date in `[StartDate, StartDate + timeFrameDays)`; skip remainder <= 0.
3. Firm orders first: per part, `balance(t) = onHand + inbound(<= t) - firm SO(need <= t)` at every event date
   (inbound, SO need, bucket dates); `protected(t) = min(balance(t'))` for event dates `t' >= t`.
4. Buckets by (date, plan uid): `covered = min over BOM parts (isAlternate=0) of floor((protected - used) / bomQty)`,
   clamped to `[0, remainder]`; `used += covered * bomQty`; `short = remainder - covered`.
5. Value = short baskets x average `SalesOrderLine.value / quantity` of that basket (all SO lines).
6. `firmOrdersAtRisk` = distinct SO ids with a line short in the scenario netting but not in the base netting
   (the /actions netting; base dates as "committed", shifted dates as "expected").

7. Headline: `delta.missedWeekBaskets/Value` = sum of per-week losses (`extraShort > 0` rows), never negative:
   baskets that miss their week-start target (coverage is checked at the bucket start date). `delta.shortBaskets/Value` = net change over the horizon.

Real numbers (asOf 2026-12-11; base forecast short = 3789 baskets / 210992.11 USD; firmOrdersAtRisk = 0 for all):

| supplier | +3d missed week-start baskets / USD | +3d net baskets | +7d missed week-start baskets / USD | +7d net baskets |
|---|---|---|---|---|
| SUP-0001 | 603 / 31793.97 | -58 | 603 / 31383.97 | -12 |
| SUP-0002 | 0 / 0.00 | 0 | 31 / 1724.69 | -80 |
| SUP-0003 | 495 / 26415.05 | 36 | 913 / 47810.87 | 140 |
| SUP-0004 | 594 / 33484.06 | 374 | 821 / 46371.79 | 264 |
| SUP-0005 | 392 / 19971.08 | 113 | 614 / 32643.86 | -58 |
| SUP-0006 | 425 / 22255.75 | 138 | 426 / 19710.74 | 260 |

Net can be negative or non-monotonic: buckets are covered greedily and share parts, so a delayed part can
cover a bucket less and leave the shared parts for a later bucket. Use missed week-start target numbers as the headline.
