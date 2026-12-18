<h1 align="center"><img src="docs/icon.png" height="22" alt=""> Northstar for SCO</h1>

## TL;DR

Northstar helps Sam, the CrunchCo warehouse manager, make Monday-morning decisions in the holiday peak on top of SCO CE 2026.1-1.7.3: supplier on-time KPI (Task 1), next-expiring eligible lot API (Task 2), weather-driven humidity alerts as SCO issues (Task 3), a dashboard with a late-inbound action queue (Task 4), and Power BI supplier report.

Online demo: https://northstar.antonyartsev.com (read-only, no login; full CrunchCo dataset in a live SCO instance).

## Install and run

Follow the [clean-clone installation guide](release/review-stage/INSTALL.md#full-install-from-a-clean-clone) to start SCO Community Edition 2026.1-1.7.3, import the pinned CrunchCo dataset, install the SCO modules and open Northstar locally.

To install the SCO classes and REST apps as the IPM package `northstar-sco` instead, follow the IPM alternative in step 6 of the [same guide](release/review-stage/INSTALL.md#full-install-from-a-clean-clone). The SCO image has no IPM, so the guide installs IPM first.

## Try the warehouse workflow

1. Open **Analytics Workbench** and read the supplier report. The December 11 snapshot has six suppliers, with 994 of 1,667 delivered lines on time (59.63%).
2. Look up a product in the expiry view to find an eligible lot that can still ship. The API skips lots that expire within 21 days.
3. Inspect the warehouse humidity view for the current cycle. The demo uses synthetic warehouse-zone readings and retains their provenance.
4. Open the action queue to see late inbound lines and compare the impact of a supplier delay.

## Third-party material

The CrunchCo dataset and SCO model come from the contest setup. Map boundaries come from U.S. Census data via ipyleaflet. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Team

- [Anton Yartsev](https://community.intersystems.com/user/anton-yartsev)
- [Kenneth Smith (Doc)](https://community.intersystems.com/user/doc)

## Technology bonus rules — December 7, 2026

[Official announcement and organizer comments](https://community.intersystems.com/post/technology-bonuses-intersystems-programming-contest-holiday-rush-supply-chain#comment-288989). Irène confirmed Power BI and Tableau are the only qualifying external BI tools. Streamlit remains a companion/Community Idea candidate, not a BI bonus claim. Use the organizer's three-column README Bonus Table; mark Added with + only after supporting proof exists. Code-dependent bonus work must finish by Dec 20 at 11:59 PM ET. Dec 21–27 only claims requiring no code changes may be added; organizer-discretion blocking fixes cannot add features or qualify new bonuses. All deadlines 11:59 PM ET. Bonus requests outside README do not count.

## Bonus Table

The sole organizer-facing bonus table. A + marks a bonus we claim with proof; organizer verification may still be pending.

| Bonus Title | Proof | Added |
| --- | --- | --- |
| Build Your Own Dataset | Own synthetic warehouse-zone humidity model and weather files (IEM archive for KMDT), loaded into SCO through Data Integration and used for Task 3 alerts: [humidity/README.md](humidity/README.md), [humidity/test](humidity/test), [humidity/weather-mock](humidity/weather-mock) | + |
| Business Intelligence Visualization | Power BI report on the native SCO supplier KPI with a supplier slicer, checked against live SCO data: [analytics/powerbi](analytics/powerbi), [verification steps](analytics/powerbi/README.md#quick-start-local-desktop) | + |
| Embedded Python | Pegging and netting of supply against demand runs as Embedded Python methods inside IRIS (`[ Language = python ]`): [pegging/HR.PeggingAPI.cls](pegging/HR.PeggingAPI.cls) | + |
| Docker Container Usage | SCO via the official contest Docker setup, module installers run in the SCO container, adapter image [analytics/Dockerfile](analytics/Dockerfile), weather mock [humidity/weather-mock/Dockerfile](humidity/weather-mock/Dockerfile), steps in [release/review-stage/INSTALL.md](release/review-stage/INSTALL.md) | + |
| IPM Package Deployment | Published as [`northstar-sco 1.0.0`](https://pm.community.intersystems.com/packages/northstar-sco/latest) in the public IPM registry ([module.xml](module.xml)). `zpm "install northstar-sco"` passes on a clean SCO CE 2026.1-1.7.3 container (IPM 0.10.10): all lifecycle phases SUCCESS, the three `/api/hr/*` REST apps are created. Steps: [INSTALL.md step 6](release/review-stage/INSTALL.md#full-install-from-a-clean-clone) | + |
| Online Demo | https://northstar.antonyartsev.com (read-only Northstar UI and APIs on a live SCO CE 2026.1-1.7.3 with the full CrunchCo dataset, no login needed) | + |
| Implement an InterSystems Community Idea | Implements [DPI-I-710](https://ideas.intersystems.com/ideas/DPI-I-710) ("Run IRIS BI from Streamlit", status: Community Opportunity) so Sam can run read-only IRIS BI MDX analyses (such as `SupplyShipmentCube` supplier on-time/late breakdown) and inspect saved dashboards directly from Streamlit via `/api/deepsee/v3`: [analytics/streamlit_iris_bi.py](analytics/streamlit_iris_bi.py), [analytics/iris_bi.py](analytics/iris_bi.py), [analytics/test_iris_bi.py](analytics/test_iris_bi.py) | + |
| Find a Bug in Supply Chain Orchestrator | Two reproducible SCO CE 2026.1-1.7.3 bugs with steps to reproduce: [sco-bug-reports#75](https://github.com/intersystems-community/sco-bug-reports/issues/75) (Data API: a uid with `/` is accepted on create, but GET/PUT/PATCH/DELETE by uid answer an HTML 404), [sco-bug-reports#76](https://github.com/intersystems-community/sco-bug-reports/issues/76) (SalesShipmentCube: a shipment predicted exactly 8 hours late falls into "Unknown"). Also reported: [sco-bug-reports#61](https://github.com/intersystems-community/sco-bug-reports/issues/61) (Data API documentation). Organizer verification pending. | + |
| Complete the Survey | Completed the [contest participant questionnaire](https://forms.cloud.microsoft/r/AGuRKF5Jpn) on 2026-12-17 with SCO CE 2026.1-1.7.3 developer feedback (linked to `AntonYartsev/northstar-sco`). | + |
| First Article on Developer Community | | |
| Second Article on Developer Community | | |
| Video | | |
