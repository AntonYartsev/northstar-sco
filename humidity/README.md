# Holiday Rush — Humidity Integration (SCO Side, Task 3)

Native InterSystems SCO implementation of Holiday Rush Task 3:
ingest external warehouse weather CSVs (`LOC-WARE-001`), derive indoor warehouse zone humidity via a deterministic synthetic model, rebuild an inventory-lot Business Intelligence cube, open/close SCO Issues via a Business KPI, and expose zone status over REST.

> **SYNTHETIC MODEL NOTICE:** All zone parameters, product-to-zone assignments, and category humidity/condensation limits below are explicit **assumptions** (`synthetic=true`, `generatorVersion="hr-humidity-synthetic-1"`), not real warehouse sensor readings. The model is 100% deterministic (no randomness).

## Architecture & SCO Features

1. **Data Integration (`HR.Humidity.Integration.*`)** — follows the SCO Workbench integration generator class shape:
   - `HR.Humidity.Weather` (`%Persistent`) — stores CSV columns with unique upsert index `Key (locationId, issuedAt, kind, validAt)`.
   - `HR.Humidity.Integration.Message.WeatherRequest` (`Ens.Request`) — typed row message.
   - `HR.Humidity.Integration.DTL.WeatherTransformation` (`Ens.DataTransformDTL`, `create='existing'`).
   - `HR.Humidity.Integration.BP.WeatherProcess` (`Ens.BusinessProcessBPL`) — upserts into `HR.Humidity.Weather` by `KeyOpen` + DTL.
   - `HR.Humidity.Integration.BS.WeatherService` (`Ens.BusinessService`, `EnsLib.File.InboundAdapter`) — polls `/external/hr-weather/in` for `weather_*.csv`, archives processed files to `/external/hr-weather/done`, and triggers `HR.Humidity.Cycle.Run(asOf)` once per stored warehouse file.
   - Registered on the running production `SC.Core.BP.SCDefaultProduction` via `Ens.Config.Production` / `Ens.Config.Item` + `Ens.Director.UpdateProduction` (`HR.Humidity.Install`).

2. **Synthetic Zone Model (`HR.Humidity.Model`, `HR.Humidity.ZoneReading`, `HR.Humidity.LotRisk`)**:
   - **Indoor dew point** (baseline `2.0 °C`, assumption):
     `Td_indoor = 2.0 + draftFactor * (Td_outdoor - 2.0)`
   - **Zone RH** from `Td_indoor` and zone setpoint temperature using the Magnus formula (Sonntag 1990, `b=17.62`, `c=243.12`).
   - **Zones (assumptions):**

     | Zone | `draftFactor` | Setpoint (°C) | Assigned Categories |
     |---|---:|---:|---|
     | `Z-DOCK` | 0.8 | 12 | Chocolate, Beverage |
     | `Z-BULK` | 0.4 | 16 | Candy, Nuts (and fallback default) |
     | `Z-PICK` | 0.3 | 18 | Cookies, Snacks |
     | `Z-PACK` | 0.2 | 19 | Packaging |

   - **Product-to-category mapping** (from `SC_Data.Product`):
     - Component parts (`PART001`–`PART016`) use `productCategory` directly (`Candy`, `Cookies`, `Chocolate`, `Beverage`, `Nuts`, `Snacks`, `Packaging`).
     - CrunchCo finished goods (`PROD*`, `productCategory='Gift Basket'`) map via `productFamily` (`Cookies`, `Candy`, `Chocolate`, `Nuts`, and `Mixed` -> `Snacks`).
   - **Category risk limits (assumptions):**
     - `Candy`: zone RH > `40%`
     - `Cookies`: zone RH > `50%`
     - `Nuts`: zone RH > `65%`
     - `Chocolate`: condensation margin `(zoneTempC - indoorDewC) < 3.0 °C`
     - `Snacks`, `Beverage`: zone RH > `50%`
     - `Packaging`: none
   - **Per-lot risk (`HR.Humidity.LotRisk`):**
     - `alert`: latest observation at or before `asOf` breaches the category limit (`horizonH = 0`).
     - `watch`: current reading is OK, but at least one forecast point within `(asOf, asOf + 48h]` breaches (`horizonH > 0`).
     - `ok`: no breach now or in the 48 h forecast.

3. **Business KPI & Issue Management (`HR.Humidity.Cube`, `HR.Humidity.Cycle`, `kpi-definition.json`)**:
   - DeepSee cube `HRHumidity` with `sourceClass="SC.Data.ProductInventory"` (required because SCO maps KPI listing rows to inventory lots by cube fact source `%ID`).
   - Dimensions `zone` and `risk` via `sourceExpression` lookups on `HR.Humidity.LotRisk`; default listing `HRHumidityListing` (`uid,productId,quantity`).
   - Issue KPI `HRHumidityAlert` (`issueKpi: true`, `baseObject: "ProductInventory"`, `valueType: "raw"`, `kpiConditions: ["[risk].[H1].[risk].&[alert]"]`, dimension `zone`).
   - `HR.Humidity.Cycle.Run(asOf)` computes the model, rebuilds `HRHumidity`, and calls `SC.Core.Util.KpiIssueUtil.updateIssuesForKpi` natively (verified inside the background `WeatherService` production job), opening issues for newly breaching lots and closing cleared lots with `resolutionType = "noLongerValid"`.

4. **REST API (`/api/hr/humidity`, dispatch `HR.Humidity.API`, `AutheEnabled=32`)**:
   - `GET /api/hr/humidity/zones[?asOf=YYYY-MM-DDTHH:MM:SSZ]` — per-zone current indoor reading, 48 h forecast max RH / min margin, zone status (`ok`/`watch`/`alert`), lot counts, and open `HRHumidityAlert` issue UIDs. Read-only: without `asOf` it returns the last completed cycle (model, cube and issues published together at the end of `HR.Humidity.Cycle.Run`); `404` if there is none or the given `asOf` did not complete, `503` while a cycle is running (shared/exclusive lock on `^HR.Humidity.Lock`).
     - `current: true` only when `asOf` is the published cycle and `^HR.Humidity.Current`, `^HR.Humidity.CubeAsOf` and the completed-cycle marker agree. Every `POST /run` unpublishes the current cycle first (for any `asOf`), so after a failed run `GET /zones` without `asOf` returns `404` until a cycle completes.
     - `openIssueUids` is live SCO issue state, so it is returned only for the current cycle. A historical read (`current: false`) returns that cycle's readings and lot risks without issue state.
   - `POST /api/hr/humidity/run[?asOf=YYYY-MM-DDTHH:MM:SSZ]` — runs `HR.Humidity.Cycle.Run` and returns `{asOf, kpiissues}`. Requires `%Admin_Manage:USE` (for example `superuser`); a read-only API user gets `403` and the current cycle stays published. On failure it returns `500` with the fixed body `{"error": "humidity cycle failed; see server log"}`; the full status is written to the Interoperability event log (`Ens_Util.Log`, `SourceClass = 'HR.Humidity.API'`).

## Observed SCO Platform Defect & Workaround

- **SCO CE `2026.1-1.7.3` (`SC.Core.Util.KpiIssueUtil.checkKpiIssueExist`):** returns `1` even when the only `SC_Data.Issue` row for `(triggerObjectId, impactedObjectId)` has `status = 'closed'` and `resolutionType = 'noLongerValid'` (also observed that `processDatedKpiIssues` leaves `closeTime` empty). As a result, a recurring storm on the same inventory lots reports `newIssue: 0, existIssue: N` and leaves 0 open issues.
- **Workaround in `HR.Humidity.Cycle`:** right before calling `updateIssuesForKpi`, `ReopenRecurringIssues` reopens prior `status = 'closed'` `HRHumidityAlert` issues (`status = 'open'`, `resolutionType` and `closeTime` cleared) **only** for lots currently in `risk = 'alert'` that have no active `HRHumidityAlert` issue. Per lot, only the latest issue (highest ID) is a candidate, and only if it was closed automatically with `resolutionType = 'noLongerValid'`; a manual closure is never reversed (that lot then stays without an open issue, because of the same defect). The issue uid is kept and no `SC_Data.Issue` row is deleted, so a lot that breaches again shows one recurring issue. Prior resolution metadata is not kept on reopen (no incident history yet).

## How to Run

```sh
# 1. Install (idempotent — safe to run repeatedly)
sh humidity/install.sh

# 2. Run end-to-end verification (calm -> storm 95% RH -> calm -> forecast-only storm = watch)
python3 humidity/check.py
```

Environment overrides (optional):
- `SCO_CONTAINER` (default `sco-ce-setup-sco-1`)
- `SCO_BASE_URL` (default `http://127.0.0.1:52773`)
- `SCO_AUTH` (default `superuser:SYS`)
- `SCO_WEATHER_DIR` (default: host side of the container's `/external` bind mount + `/hr-weather`, found with `docker inspect`)
