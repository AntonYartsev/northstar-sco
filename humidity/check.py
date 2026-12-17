#!/usr/bin/env python3
"""End-to-end verification for Holiday Rush Task 3 (Humidity SCO integration).

Python 3 standard library only.
Checks:
  1. KPI definition HRHumidityAlert exists and is active with issueKpi=true.
  2. Drop calm CSV -> archived to done/, 0 open HRHumidityAlert issues, /zones all ok.
  3. Drop storm CSV (RH 95%) -> >0 open issues strictly on lots in breaching zones,
     /zones matches (Z-DOCK & Z-BULK alert, Z-PICK & Z-PACK ok, openIssueUids match).
  4. Drop calm CSV again -> 0 open issues, storm issues closed with resolutionType=noLongerValid,
     /zones all ok again.
  4b. Drop forecast-only CSV (calm now, storm forecast +12 h) -> Z-DOCK & Z-BULK "watch",
     no alert lots, still 0 open issues (issues are raised for alert only).
  5. POST /api/hr/humidity/run returns kpiissues counts.
  6. A failed POST /run (other asOf) unpublishes the current cycle (GET /zones 404); a rerun restores it.
  7. Optional (SCO_RO_AUTH=user:pass set): a read-only user gets 403 on POST /run; the cycle stays published.
     Its 500 body is a fixed text; the internal status is logged to Ens_Util.Log only.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import subprocess
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEST_DIR = HERE / "test"
CALM_FILE = TEST_DIR / "weather_LOC-WARE-001_2026121106.csv"
STORM_FILE = TEST_DIR / "weather_LOC-WARE-001_2026121112.csv"
WATCH_FILE = TEST_DIR / "weather_LOC-WARE-001_2026121118.csv"

BASE_URL = os.environ.get("SCO_BASE_URL", "http://127.0.0.1:52773").rstrip("/")
AUTH = os.environ.get("SCO_AUTH", "superuser:SYS")
def _default_weather_dir() -> str:
    # Host side of the SCO container's /external bind mount.
    out = subprocess.run(
        ["docker", "inspect", os.environ.get("SCO_CONTAINER", "sco-ce-setup-sco-1"), "--format",
         '{{range .Mounts}}{{if eq .Destination "/external"}}{{.Source}}{{end}}{{end}}'],
        capture_output=True, text=True, check=True).stdout.strip()
    return out + "/hr-weather"


WEATHER_DIR = Path(os.environ.get("SCO_WEATHER_DIR") or _default_weather_dir())
IN_DIR = WEATHER_DIR / "in"
DONE_DIR = WEATHER_DIR / "done"
KPI_NAME = "HRHumidityAlert"
TIMEOUT_S = int(os.environ.get("HR_CHECK_TIMEOUT", "30"))

_AUTH_HEADER = "Basic " + base64.b64encode(AUTH.encode("utf-8")).decode("ascii")


def http_json(method: str, path: str, body: dict | None = None, auth: str | None = None) -> tuple[int, object]:
    url = BASE_URL + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    header = "Basic " + base64.b64encode(auth.encode("utf-8")).decode("ascii") if auth else _AUTH_HEADER
    headers = {"Authorization": header, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return err.code, parsed


def sql_query(query: str) -> list[dict]:
    code, resp = http_json("POST", "/api/atelier/v1/SC/action/query", {"query": query})
    if code != 200 or not isinstance(resp, dict):
        raise RuntimeError(f"Atelier SQL failed (HTTP {code}): {resp}")
    errors = resp.get("status", {}).get("errors", [])
    if errors:
        raise RuntimeError(f"Atelier SQL error: {errors}")
    return resp.get("result", {}).get("content", [])


def last_cycle_log_id() -> int:
    rows = sql_query(
        "SELECT TOP 1 ID FROM Ens_Util.Log "
        "WHERE ConfigName = 'HR.Humidity.Integration.BS.WeatherService' "
        "AND Text LIKE 'Humidity cycle %' ORDER BY ID DESC"
    )
    return int(rows[0]["ID"]) if rows else 0


def drop_and_wait(src: Path, expected_as_of: str) -> tuple[bool, str]:
    prev_id = last_cycle_log_id()
    before_done = set(p.name for p in DONE_DIR.iterdir()) if DONE_DIR.exists() else set()
    tmp_dst = IN_DIR / f".tmp_{src.name}_{os.getpid()}"
    dst = IN_DIR / src.name
    shutil.copyfile(src, tmp_dst)
    os.replace(tmp_dst, dst)

    deadline = time.monotonic() + TIMEOUT_S
    log_text = ""
    while time.monotonic() < deadline:
        rows = sql_query(
            f"SELECT TOP 5 ID, Type, Text FROM Ens_Util.Log "
            f"WHERE ConfigName = 'HR.Humidity.Integration.BS.WeatherService' "
            f"AND ID > {prev_id} AND Text LIKE 'Humidity cycle %' ORDER BY ID DESC"
        )
        if rows and not dst.exists():
            log_text = rows[0]["Text"]
            if f"Humidity cycle {expected_as_of} " in log_text:
                after_done = set(p.name for p in DONE_DIR.iterdir()) if DONE_DIR.exists() else set()
                new_done = [n for n in after_done - before_done if n.startswith(src.name)]
                if new_done:
                    return True, log_text
        time.sleep(0.5)
    return False, f"timeout waiting for {src.name} ({expected_as_of}); in_exists={dst.exists()}; last_log={log_text!r}"


RUN_ERROR = "humidity cycle failed; see server log"


def api_error_log_id() -> int:
    rows = sql_query("SELECT MAX(ID) AS M FROM Ens_Util.Log")
    return int(rows[0]["M"] or 0) if rows else 0


def get_issues() -> list[dict]:
    return sql_query(
        f"SELECT uid, status, impactedObjectType, impactedObjectId, triggerType, triggerObjectId, resolutionType "
        f"FROM SC_Data.Issue WHERE triggerObjectId = '{KPI_NAME}'"
    )


def get_lot_risks(as_of: str) -> dict[str, dict]:
    rows = sql_query(
        f"SELECT lotUid, productId, category, zoneId, risk, rh, limitValue, limitType, horizonH "
        f"FROM HR_Humidity.LotRisk WHERE asOf = '{as_of}'"
    )
    return {r["lotUid"]: r for r in rows}


def main() -> int:
    results: list[tuple[str, bool, str]] = []

    def record(name: str, ok: bool, detail: str) -> None:
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}: {detail}")
        results.append((name, ok, detail))

    # 1. KPI definition check
    code, defs = http_json("GET", "/api/SC/scbi/v1/kpi/definitions")
    items = defs if isinstance(defs, list) else (defs.get("content", []) if isinstance(defs, dict) else [])
    kpi = next((x for x in items if isinstance(x, dict) and x.get("name") == KPI_NAME), None)
    kpi_ok = (
        code == 200
        and kpi is not None
        and kpi.get("issueKpi") is True
        and kpi.get("baseObject") == "ProductInventory"
        and kpi.get("deepseeKpiSpec", {}).get("cube") == "HRHumidity"
    )
    record("kpi-definition", kpi_ok, f"HTTP {code}, present={kpi is not None}")

    # 2. Calm file #1
    ok_drop, detail = drop_and_wait(CALM_FILE, "2026-12-11T06:00:00Z")
    record("calm1-ingest", ok_drop, detail)

    open_issues_1 = [i for i in get_issues() if i.get("status") == "open"]
    record("calm1-open-issues", len(open_issues_1) == 0, f"open={len(open_issues_1)} (expected 0)")

    code, zones_1 = http_json("GET", "/api/hr/humidity/zones")
    z1_map = {z["zoneId"]: z for z in zones_1.get("zones", [])} if isinstance(zones_1, dict) else {}
    calm1_zones_ok = (
        code == 200
        and zones_1.get("asOf") == "2026-12-11T06:00:00Z"
        and zones_1.get("synthetic") is True
        and set(z1_map.keys()) == {"Z-DOCK", "Z-BULK", "Z-PICK", "Z-PACK"}
        and all(z["status"] == "ok" and z["lotsAtRisk"] == 0 and len(z["openIssueUids"]) == 0 for z in z1_map.values())
    )
    record(
        "calm1-zones-api",
        calm1_zones_ok,
        f"HTTP {code}, statuses={ {k: v['status'] for k, v in z1_map.items()} }",
    )

    # 3. Storm file (RH 95%)
    ok_drop, detail = drop_and_wait(STORM_FILE, "2026-12-11T12:00:00Z")
    record("storm-ingest", ok_drop, detail)

    storm_issues = [i for i in get_issues() if i.get("status") == "open"]
    storm_issue_uids = {i["uid"] for i in storm_issues}
    storm_risks = get_lot_risks("2026-12-11T12:00:00Z")
    alert_lots = {uid for uid, r in storm_risks.items() if r["risk"] == "alert"}
    non_alert_lots = {uid for uid, r in storm_risks.items() if r["risk"] != "alert"}
    impacted_lots = {i["impactedObjectId"] for i in storm_issues}

    issues_match_lots = (
        len(storm_issues) > 0
        and len(storm_issues) == len(alert_lots)
        and impacted_lots == alert_lots
        and impacted_lots.isdisjoint(non_alert_lots)
        and all(
            i["impactedObjectType"] == "ProductInventory" and i["triggerType"] == "KPI"
            for i in storm_issues
        )
    )
    alert_zones = sorted({storm_risks[u]["zoneId"] for u in alert_lots})
    record(
        "storm-open-issues",
        issues_match_lots,
        f"open={len(storm_issues)}, alertLots={len(alert_lots)}, alertZones={alert_zones}",
    )

    code, zones_2 = http_json("GET", "/api/hr/humidity/zones")
    z2_map = {z["zoneId"]: z for z in zones_2.get("zones", [])} if isinstance(zones_2, dict) else {}
    api_open_uids = {u for z in z2_map.values() for u in z.get("openIssueUids", [])}
    storm_zones_ok = (
        code == 200
        and zones_2.get("asOf") == "2026-12-11T12:00:00Z"
        and z2_map.get("Z-DOCK", {}).get("status") == "alert"
        and z2_map.get("Z-BULK", {}).get("status") == "alert"
        and z2_map.get("Z-PICK", {}).get("status") == "ok"
        and z2_map.get("Z-PACK", {}).get("status") == "ok"
        and api_open_uids == storm_issue_uids
        and all(len(z["openIssueUids"]) == z["lotsAlert"] for z in z2_map.values())
    )
    record(
        "storm-zones-api",
        storm_zones_ok,
        f"HTTP {code}, statuses={ {k: (v['status'], v['lotsAlert'], len(v['openIssueUids'])) for k, v in z2_map.items()} }",
    )

    # 4. Calm file #2 -> storm issues closed with noLongerValid
    ok_drop, detail = drop_and_wait(CALM_FILE, "2026-12-11T06:00:00Z")
    record("calm2-ingest", ok_drop, detail)

    all_issues_after = get_issues()
    by_uid = {i["uid"]: i for i in all_issues_after}
    open_issues_after = [i for i in all_issues_after if i.get("status") == "open"]
    closed_storm = [
        by_uid[u]
        for u in storm_issue_uids
        if u in by_uid and by_uid[u].get("status") == "closed" and by_uid[u].get("resolutionType") == "noLongerValid"
    ]
    calm2_issues_ok = len(open_issues_after) == 0 and len(closed_storm) == len(storm_issue_uids) and len(storm_issue_uids) > 0
    record(
        "calm2-issues-closed",
        calm2_issues_ok,
        f"open={len(open_issues_after)}, stormClosedNoLongerValid={len(closed_storm)}/{len(storm_issue_uids)}",
    )

    code, zones_3 = http_json("GET", "/api/hr/humidity/zones")
    z3_map = {z["zoneId"]: z for z in zones_3.get("zones", [])} if isinstance(zones_3, dict) else {}
    calm2_zones_ok = (
        code == 200
        and zones_3.get("asOf") == "2026-12-11T06:00:00Z"
        and all(z["status"] == "ok" and z["lotsAtRisk"] == 0 and len(z["openIssueUids"]) == 0 for z in z3_map.values())
    )
    record(
        "calm2-zones-api",
        calm2_zones_ok,
        f"HTTP {code}, statuses={ {k: v['status'] for k, v in z3_map.items()} }",
    )

    # 4b. Forecast-only breach -> watch, no alert, no issues
    watch_as_of = "2026-12-11T18:00:00Z"
    ok_drop, detail = drop_and_wait(WATCH_FILE, watch_as_of)
    record("watch-ingest", ok_drop, detail)

    watch_risks = get_lot_risks(watch_as_of)
    watch_lots = {u: r for u, r in watch_risks.items() if r["risk"] == "watch"}
    watch_zones = sorted({r["zoneId"] for r in watch_lots.values()})
    alert_count = sum(1 for r in watch_risks.values() if r["risk"] == "alert")
    horizons = sorted({float(r["horizonH"]) for r in watch_lots.values()})
    open_watch = [i for i in get_issues() if i.get("status") == "open"]
    watch_model_ok = (
        len(watch_lots) > 0 and alert_count == 0 and watch_zones == ["Z-BULK", "Z-DOCK"]
        and horizons == [12.0] and len(open_watch) == 0
    )
    record(
        "watch-model",
        watch_model_ok,
        f"watchLots={len(watch_lots)}, alertLots={alert_count}, watchZones={watch_zones}, horizonH={horizons}, openIssues={len(open_watch)}",
    )

    code, zones_w = http_json("GET", "/api/hr/humidity/zones")
    zw_map = {z["zoneId"]: z for z in zones_w.get("zones", [])} if isinstance(zones_w, dict) else {}
    expected_w = {"Z-DOCK": "watch", "Z-BULK": "watch", "Z-PICK": "ok", "Z-PACK": "ok"}
    watch_zones_ok = (
        code == 200
        and zones_w.get("asOf") == watch_as_of
        and {k: v["status"] for k, v in zw_map.items()} == expected_w
        and all(v["lotsAlert"] == 0 and not v["openIssueUids"] for v in zw_map.values())
        and sum(v["lotsWatch"] for v in zw_map.values()) == len(watch_lots)
    )
    record(
        "watch-zones-api",
        watch_zones_ok,
        f"HTTP {code}, statuses={ {k: (v['status'], v['lotsWatch']) for k, v in zw_map.items()} }",
    )

    # 5. POST /api/hr/humidity/run
    code, run_resp = http_json("POST", "/api/hr/humidity/run?asOf=2026-12-11T06:00:00Z")
    ki = run_resp.get("kpiissues", {}) if isinstance(run_resp, dict) else {}
    run_ok = (
        code == 200
        and run_resp.get("asOf") == "2026-12-11T06:00:00Z"
        and all(k in ki for k in ("totalImpactedRecords", "newIssue", "existIssue", "closedIssue"))
        and ki.get("totalImpactedRecords") == 0
    )
    record("post-run-api", run_ok, f"HTTP {code}, body={run_resp}")

    # 6. A failed cycle for another asOf unpublishes the current cycle; a successful rerun restores it.
    prev_api_log = api_error_log_id()
    code_f, body_f = http_json("POST", "/api/hr/humidity/run?asOf=2000-01-01T00:00:00Z")
    code_z, _ = http_json("GET", "/api/hr/humidity/zones")
    record("failed-run-unpublishes-current", code_f == 500 and code_z == 404, f"run HTTP {code_f}, zones HTTP {code_z}")
    # The 500 body is a fixed text; the internal status is only in the server log.
    logged = sql_query(
        f"SELECT Text FROM Ens_Util.Log WHERE SourceClass = 'HR.Humidity.API' AND SourceMethod = 'Run' "
        f"AND Type = 2 AND ID > {prev_api_log}"
    )
    log_text = logged[0]["Text"] if logged else ""
    record(
        "failed-run-sanitized",
        body_f == {"error": RUN_ERROR} and len(logged) == 1 and log_text != "" and log_text not in json.dumps(body_f),
        f"body={body_f}, serverLog={log_text!r}",
    )
    code_r, _ = http_json("POST", "/api/hr/humidity/run?asOf=2026-12-11T06:00:00Z")
    code_z, zones_4 = http_json("GET", "/api/hr/humidity/zones")
    restored = code_r == 200 and code_z == 200 and isinstance(zones_4, dict) and zones_4.get("asOf") == "2026-12-11T06:00:00Z" and zones_4.get("current") is True
    record("rerun-restores-current", restored, f"run HTTP {code_r}, zones HTTP {code_z}")

    # 7. Optional: a read-only user (SCO_RO_AUTH=user:pass, no %Admin_Manage) gets 403 on /run and the cycle stays published.
    ro_auth = os.environ.get("SCO_RO_AUTH")
    if ro_auth:
        code_ro, body_ro = http_json("POST", "/api/hr/humidity/run?asOf=2000-01-01T00:00:00Z", auth=ro_auth)
        code_z, zones_5 = http_json("GET", "/api/hr/humidity/zones", auth=ro_auth)
        kept = isinstance(zones_5, dict) and zones_5.get("asOf") == "2026-12-11T06:00:00Z" and zones_5.get("current") is True
        record("read-only-run-forbidden", code_ro == 403 and code_z == 200 and kept, f"run HTTP {code_ro} {body_ro}, zones HTTP {code_z}")

    failed = [r for r in results if not r[1]]
    print(f"\nSummary: {len(results) - len(failed)}/{len(results)} passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
