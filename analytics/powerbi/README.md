# Northstar Power BI supplier performance

Power BI is an optional external BI consumer of the canonical native SCO KPI, not a required application runtime. Desktop is our local authoring/qualification path; Service/Fabric is an alternative delivery path. No second KPI or snapshot fallback is introduced.

## Quick start: local Desktop

1. On the authorized SCO host or a machine with approved SCO connectivity, configure the existing Northstar adapter's `HR_SCO_ORIGIN`, `HR_SCO_USER`, and `HR_SCO_PASSWORD` securely in the operator's process environment. Never put credentials in Git, PBIP, command history, or chat.
2. From the repository root run `python analytics/local_analytics.py --port 8515`. Confirm that GET `http://127.0.0.1:8515/api/hr/v1/analytics/supplier-report` returns the native report contract. This adapter is deliberately loopback-only. Do not expose or reverse-proxy it unchanged.
3. Open [project/Northstar.pbip](project/Northstar.pbip) in a supported Power BI Desktop version with PBIP/PBIR support. The report contains five visuals, supplier slicer, measures, and source provenance. Select anonymous authentication for the local Northstar connection only; SCO authentication remains in the adapter.
4. Refresh, check the six supplier groups and the acceptance vectors below, then save locally. Do not commit local settings or the model data cache.
5. If authoring manually, create the required text parameter `AnalyticsOrigin` from [AnalyticsOrigin.pq](AnalyticsOrigin.pq), use [supplier-report.pq](supplier-report.pq) as the `SupplierPerformance` table query, and retain [measures.dax](measures.dax).

## Power BI Service / Fabric (including Mac browser users)

The editable report and semantic model definitions are in `project/`. Review [Microsoft's PBIP deployment guidance](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-deploy-fabric-cicd) and [semantic model refresh guidance](https://learn.microsoft.com/en-us/power-bi/connect-data/refresh-data). An authorized workspace with suitable capacity/licensing and permissions is required. An approved deployment can use Desktop publishing or the supported Fabric definition deployment workflow. This candidate does not include an automatic cloud deployment, workspace creation or a public endpoint.

The Import-mode text parameter `AnalyticsOrigin` defaults to `http://127.0.0.1:8515`. In a deployment configure it to an approved analytics origin reachable by the refresh engine. The query uses `Web.Contents(AnalyticsOrigin, [RelativePath="api/hr/v1/analytics/supplier-report"])`. Ordinary query parameters and RelativePath are documented refresh-compatible patterns; validate the actual connector, credentials and refresh in the selected environment. Do not confuse this with DirectQuery or dynamic M query parameters.

- For a private source, qualify an authorized data gateway on a supported host that can reach the adapter. A cloud refresh cannot reach the Mac's or isolated Windows qualification host's localhost directly. Loopback gateway compatibility must be tested on the chosen host.
- For an HTTPS source, use only an approved read-only analytics endpoint and supported data-source authentication. The existing loopback adapter is not such a deployment. Do not expose SCO administration, import or humidity-write routes, or embed SCO passwords in a model. Coordinate with Anton's hosting plan.
- Configure credentials in the semantic model settings, check connectivity, run Refresh now, verify refresh history and report provenance, then test browser/mobile viewing. If refresh fails, Power BI Import mode can retain the last successful data; show its generation timestamp and do not call it current. No reference fallback is permitted.

## Acceptance vectors (CrunchCo pinned reference)

| Selection | On time | Eligible | Precise ratio |
|---|---:|---:|---:|
| All | 994 | 1667 | 59.628074% |
| SUP-0001 | 169 | 304 | 55.592105% |
| SUP-0002 | 165 | 292 | 56.506849% |
| SUP-0003 | 185 | 276 | 67.028986% |
| SUP-0004 | 160 | 259 | 61.776062% |
| SUP-0005 | 153 | 267 | 57.303371% |
| SUP-0006 | 162 | 269 | 60.223048% |
| SUP-0001 + SUP-0003 | 354 | 580 | 61.034483% |

Validate summed counts rather than averaged supplier percentages; preserve reportId, classification and generatedAt. Check missing count and zero denominator behavior, refresh failure and recovery, and parity with the native report for the same generation. Do not assume separate refreshes have identical report IDs. The native KPI's rounded display is not the precise ratio.

## Rebuild and evidence

`python analytics/powerbi/build_pbip.py --model analytics/powerbi/model.bim --out /new/private/project` reproduces the project definitions. Optional reference-mode generation is for offline authoring only; it is not live proof. To verify against live data, load the CrunchCo dataset into SCO, refresh [project/Northstar.pbip](project/Northstar.pbip) through the local adapter (see Quick start) and compare the six supplier groups with the acceptance vectors above.
