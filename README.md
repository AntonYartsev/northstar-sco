<h1 align="center"><img src="docs/icon.png" height="22" alt=""> Northstar for SCO</h1>

## TL;DR

Northstar helps Sam, the CrunchCo warehouse manager, make Monday-morning decisions in the holiday peak on top of SCO CE 2026.1-1.7.3: supplier on-time KPI (Task 1), next-expiring eligible lot API (Task 2), weather-driven humidity alerts as SCO issues (Task 3), a dashboard with a late-inbound action queue (Task 4), and Power BI supplier report.

Online demo: https://northstar.antonyartsev.com (read-only, no login; full CrunchCo dataset in a live SCO instance).

## Install and run

Follow the [clean-clone installation guide](https://github.com/AntonYartsev/northstar-sco/blob/main/release/review-stage/INSTALL.md#full-install-from-a-clean-clone) to start SCO Community Edition 2026.1-1.7.3, import the pinned CrunchCo dataset, install the SCO modules and open Northstar locally.

To install the SCO classes and REST apps as the IPM package `northstar-sco` instead, follow the IPM alternative in step 6 of the [same guide](https://github.com/AntonYartsev/northstar-sco/blob/main/release/review-stage/INSTALL.md#full-install-from-a-clean-clone). The SCO image has no IPM, so the guide installs IPM first. The package installs the Task 2 expiry API, pegging and the humidity classes and cube. The supplier KPI (Task 1, step 5) and the weather production with the `HRHumidityAlert` KPI (`humidity/install.sh`) remain separate steps of the same guide.

## Try the warehouse workflow

1. Open **Analytics Workbench** and read the supplier report. The December 11 snapshot has six suppliers, with 994 of 1,667 delivered lines on time (59.63%).
2. Look up a product in the expiry view to find an eligible lot that can still ship. The API skips expired lots and lots that expire less than 21 days after December 11. A lot that expires exactly on day 21 still ships (`expirationDate >= asOf + 21 days`); the organizers accept either reading of this boundary.
3. Inspect the warehouse humidity view for the current cycle. The demo uses synthetic warehouse-zone readings and retains their provenance.
4. Open the action queue to see late inbound lines and compare the impact of a supplier delay.

## Third-party material

The CrunchCo dataset and SCO model come from the contest setup. Map boundaries come from U.S. Census data via ipyleaflet. See [THIRD-PARTY-NOTICES.md](https://github.com/AntonYartsev/northstar-sco/blob/main/THIRD-PARTY-NOTICES.md).

## Team

- [Anton Yartsev](https://community.intersystems.com/user/anton-yartsev)
- [Kenneth Smith (Doc)](https://community.intersystems.com/user/doc)

## Bonus Table

The sole organizer-facing bonus table. A + marks a bonus we claim with proof; organizer verification may still be pending.

| Bonus Title | Proof | Added |
| --- | --- | --- |
| Build Your Own Dataset | Own synthetic warehouse-zone humidity model and weather files (IEM archive for KMDT), loaded into SCO through Data Integration and used for Task 3 alerts: [humidity/README.md](https://github.com/AntonYartsev/northstar-sco/blob/main/humidity/README.md), [humidity/test](https://github.com/AntonYartsev/northstar-sco/blob/main/humidity/test), [humidity/weather-mock](https://github.com/AntonYartsev/northstar-sco/blob/main/humidity/weather-mock) | + |
| Business Intelligence Visualization | Power BI report on the native SCO supplier KPI with a supplier slicer, checked against live SCO data: [analytics/powerbi](https://github.com/AntonYartsev/northstar-sco/blob/main/analytics/powerbi), [verification steps](https://github.com/AntonYartsev/northstar-sco/blob/main/analytics/powerbi/README.md#quick-start-local-desktop) | + |
| Embedded Python | Pegging and netting of supply against demand runs as Embedded Python methods inside IRIS (`[ Language = python ]`): [pegging/HR.PeggingAPI.cls](https://github.com/AntonYartsev/northstar-sco/blob/main/pegging/HR.PeggingAPI.cls) | + |
| Docker Container Usage | SCO via the official contest Docker setup, module installers run in the SCO container, adapter image [analytics/Dockerfile](https://github.com/AntonYartsev/northstar-sco/blob/main/analytics/Dockerfile), weather mock [humidity/weather-mock/Dockerfile](https://github.com/AntonYartsev/northstar-sco/blob/main/humidity/weather-mock/Dockerfile), steps in [release/review-stage/INSTALL.md](https://github.com/AntonYartsev/northstar-sco/blob/main/release/review-stage/INSTALL.md) | + |
| IPM Package Deployment | Published as [`northstar-sco 1.0.0`](https://pm.community.intersystems.com/packages/northstar-sco/latest) in the public IPM registry ([module.xml](https://github.com/AntonYartsev/northstar-sco/blob/main/module.xml)). `zpm "install northstar-sco"` passes on a clean SCO CE 2026.1-1.7.3 container (IPM 0.10.10): all lifecycle phases SUCCESS, the three `/api/hr/*` REST apps are created. Steps: [INSTALL.md step 6](https://github.com/AntonYartsev/northstar-sco/blob/main/release/review-stage/INSTALL.md#full-install-from-a-clean-clone) | + |
| Online Demo | https://northstar.antonyartsev.com (read-only Northstar UI and APIs on a live SCO CE 2026.1-1.7.3 with the full CrunchCo dataset, no login needed) | + |
| Implement an InterSystems Community Idea | Implements [DPI-I-710](https://ideas.intersystems.com/ideas/DPI-I-710) ("Run IRIS BI from Streamlit", status: Community Opportunity) so Sam can run read-only IRIS BI MDX analyses (such as `SupplyShipmentCube` supplier on-time/late breakdown) and inspect saved dashboards directly from Streamlit via `/api/deepsee/v3`: [analytics/streamlit_iris_bi.py](https://github.com/AntonYartsev/northstar-sco/blob/main/analytics/streamlit_iris_bi.py), [analytics/iris_bi.py](https://github.com/AntonYartsev/northstar-sco/blob/main/analytics/iris_bi.py), [analytics/test_iris_bi.py](https://github.com/AntonYartsev/northstar-sco/blob/main/analytics/test_iris_bi.py) | + |
| Find a Bug in Supply Chain Orchestrator | Two reproducible SCO CE 2026.1-1.7.3 bugs with steps to reproduce: [sco-bug-reports#75](https://github.com/intersystems-community/sco-bug-reports/issues/75) (Data API: a uid with `/` is accepted on create, but GET/PUT/PATCH/DELETE by uid answer an HTML 404), [sco-bug-reports#76](https://github.com/intersystems-community/sco-bug-reports/issues/76) (SalesShipmentCube: a shipment predicted exactly 8 hours late falls into "Unknown"). Also reported: [sco-bug-reports#61](https://github.com/intersystems-community/sco-bug-reports/issues/61) (Data API documentation). Organizer verification pending. | + |
| Complete the Survey | Completed the [contest participant questionnaire](https://forms.cloud.microsoft/r/AGuRKF5Jpn) on 2026-12-17 with SCO CE 2026.1-1.7.3 developer feedback (linked to `AntonYartsev/northstar-sco`). | + |
| First Article on Developer Community | [14.2%, 59.6% or 82.8%: one SCO cube, three on-time KPIs, one supplier to call](https://community.intersystems.com/post/14-2-59-6-or-82-8-one-sco-cube-three-time-kpis-one-supplier-call) | + |
| Second Article on Developer Community | [Beyond the Numbers: Building a More Human Enterprise Dashboard with InterSystems SCO and AI](https://community.intersystems.com/post/beyond-numbers-building-more-human-enterprise-dashboard-intersystems-sco-and-ai) | + |
| Video | | |
