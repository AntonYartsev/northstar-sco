#!/usr/bin/env python3
"""Holiday Rush weather mock for InterSystems SCO (EnsLib.File.InboundAdapter).

Generates one hourly CSV file per cycle from normalized IEM fixtures.
Python 3 stdlib only.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

CSV_HEADER = [
    "locationId",
    "validAt",
    "kind",
    "issuedAt",
    "temperatureC",
    "relativeHumidityPct",
    "dewPointC",
    "source",
    "scenario",
]

MAGNUS_A = 17.625
MAGNUS_B = 243.04

DEFAULT_LOCATION_ID = "LOC-WARE-001"
RECORDED_SOURCE = "iem-kmdt"
STORM_SOURCE = "scenario-storm"


def parse_iso_utc(raw: str) -> datetime:
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_rh_pct(temp_c: float, dew_point_c: float) -> float:
    td = min(dew_point_c, temp_c)
    num = math.exp((MAGNUS_A * td) / (MAGNUS_B + td))
    den = math.exp((MAGNUS_A * temp_c) / (MAGNUS_B + temp_c))
    return max(0.0, min(100.0, 100.0 * (num / den)))


def dew_point_for_rh(temp_c: float, target_rh: float) -> float:
    gamma = math.log(target_rh / 100.0) + (MAGNUS_A * temp_c) / (MAGNUS_B + temp_c)
    return (MAGNUS_B * gamma) / (MAGNUS_A - gamma)


def fmt_num(val: float) -> str:
    rounded = round(float(val), 1)
    if abs(rounded) < 0.05:
        rounded = 0.0
    return f"{rounded:.1f}"


def load_fixture(fixtures_path: Path) -> dict:
    if fixtures_path.is_file():
        target = fixtures_path
    elif fixtures_path.is_dir():
        preferred = fixtures_path / "iem_kmdt.json"
        if preferred.is_file():
            target = preferred
        else:
            candidates = sorted(fixtures_path.glob("*.json"))
            if not candidates:
                raise FileNotFoundError(f"No fixture JSON found in {fixtures_path}")
            target = candidates[0]
    else:
        raise FileNotFoundError(f"Fixtures path does not exist: {fixtures_path}")

    return json.loads(target.read_text(encoding="utf-8"))


def apply_storm_if_in_window(
    valid_dt: datetime,
    temp_c: float,
    dew_c: float,
    rh_pct: float,
    scenario: str,
    storm_start: datetime,
    storm_end: datetime,
) -> tuple[float, float, float, str]:
    """Deterministically raise dew point to RH 90-98% during the 12 h storm window."""
    if scenario != "storm" or not (storm_start <= valid_dt < storm_end):
        return temp_c, dew_c, rh_pct, RECORDED_SOURCE

    offset_h = (valid_dt - storm_start).total_seconds() / 3600.0
    progress = max(0.0, min(1.0, offset_h / 12.0))
    # Smooth deterministic curve between 91.5% and 97.0% RH
    target_rh = 91.5 + 5.5 * math.sin(math.pi * progress)

    new_dew = round(min(temp_c, dew_point_for_rh(temp_c, target_rh)), 1)
    new_rh = round(compute_rh_pct(temp_c, new_dew), 1)

    # Guarantee rounded RH stays strictly within [90.0, 98.0]
    while new_rh < 90.0 and new_dew < temp_c:
        new_dew = round(min(temp_c, new_dew + 0.1), 1)
        new_rh = round(compute_rh_pct(temp_c, new_dew), 1)
    while new_rh > 98.0 and new_dew > temp_c - 5.0:
        new_dew = round(new_dew - 0.1, 1)
        new_rh = round(compute_rh_pct(temp_c, new_dew), 1)

    return temp_c, new_dew, new_rh, STORM_SOURCE


def select_observations(observations: list[tuple[datetime, dict]], issued_dt: datetime) -> list[tuple[datetime, dict]]:
    """Return latest observation per UTC hour within (issued_dt - 24h, issued_dt]."""
    window_start = issued_dt - timedelta(hours=24)
    by_hour: dict[tuple[int, int, int, int], tuple[datetime, dict]] = {}
    for valid_dt, rec in observations:
        if window_start < valid_dt <= issued_dt:
            key = (valid_dt.year, valid_dt.month, valid_dt.day, valid_dt.hour)
            prev = by_hour.get(key)
            if prev is None or valid_dt >= prev[0]:
                by_hour[key] = (valid_dt, rec)
    return sorted(by_hour.values(), key=lambda item: item[0])


def select_forecasts(
    forecast_runs: list[tuple[datetime, list[tuple[datetime, dict]]]],
    issued_dt: datetime,
) -> list[tuple[datetime, dict]]:
    """Return forecast rows for (issued_dt, issued_dt + 48h] from the latest run <= issued_dt."""
    if not forecast_runs:
        return []

    chosen_points = forecast_runs[0][1]
    for run_dt, points in forecast_runs:
        if run_dt <= issued_dt:
            chosen_points = points
        else:
            break

    window_end = issued_dt + timedelta(hours=48)
    return [
        (valid_dt, rec)
        for valid_dt, rec in chosen_points
        if issued_dt < valid_dt <= window_end
    ]


def normalize_record(rec: dict) -> tuple[float, float, float]:
    temp_c = round(float(rec["temperatureC"]), 1)
    dew_c = round(min(temp_c, float(rec["dewPointC"])), 1)
    rh_val = rec.get("relativeHumidityPct")
    if rh_val is None or rh_val == "":
        rh_pct = round(compute_rh_pct(temp_c, dew_c), 1)
    else:
        rh_pct = round(max(0.0, min(100.0, float(rh_val))), 1)
    return temp_c, dew_c, rh_pct


def build_cycle_rows(
    location_id: str,
    issued_dt: datetime,
    observations: list[tuple[datetime, dict]],
    forecast_runs: list[tuple[datetime, list[tuple[datetime, dict]]]],
    scenario: str,
    storm_start: datetime,
    storm_end: datetime,
) -> list[list[str]]:
    issued_iso = format_iso_utc(issued_dt)
    rows: list[list[str]] = []

    for valid_dt, rec in select_observations(observations, issued_dt):
        temp_c, dew_c, rh_pct = normalize_record(rec)
        temp_c, dew_c, rh_pct, source = apply_storm_if_in_window(
            valid_dt, temp_c, dew_c, rh_pct, scenario, storm_start, storm_end
        )
        rows.append(
            [
                location_id,
                format_iso_utc(valid_dt),
                "observation",
                issued_iso,
                fmt_num(temp_c),
                fmt_num(rh_pct),
                fmt_num(dew_c),
                source,
                scenario,
            ]
        )

    for valid_dt, rec in select_forecasts(forecast_runs, issued_dt):
        temp_c, dew_c, rh_pct = normalize_record(rec)
        temp_c, dew_c, rh_pct, source = apply_storm_if_in_window(
            valid_dt, temp_c, dew_c, rh_pct, scenario, storm_start, storm_end
        )
        rows.append(
            [
                location_id,
                format_iso_utc(valid_dt),
                "forecast",
                issued_iso,
                fmt_num(temp_c),
                fmt_num(rh_pct),
                fmt_num(dew_c),
                source,
                scenario,
            ]
        )

    return rows


def write_csv_atomic(out_dir: Path, filename: str, rows: list[list[str]]) -> Path:
    final_path = out_dir / filename
    tmp_path = out_dir / f".{filename}.tmp"
    with tmp_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(CSV_HEADER)
        writer.writerows(rows)
        fh.flush()
    os.replace(tmp_path, final_path)
    return final_path


def run_mock(
    fixtures_path: Path,
    out_dir: Path,
    scenario: str,
    start_iso: str,
    hours: int,
    speed: float = 0.0,
    location_id: str | None = None,
) -> list[Path]:
    if scenario not in ("recorded", "storm"):
        raise ValueError(f"Unsupported scenario: {scenario!r}")
    if hours < 1:
        raise ValueError("--hours must be >= 1")
    if speed < 0:
        raise ValueError("--speed must be >= 0")

    fixture = load_fixture(fixtures_path)
    loc_id = location_id or fixture.get("locationId") or DEFAULT_LOCATION_ID

    observations = [
        (parse_iso_utc(rec["validAt"]), rec)
        for rec in fixture.get("observations", [])
    ]
    observations.sort(key=lambda item: item[0])

    forecast_runs: list[tuple[datetime, list[tuple[datetime, dict]]]] = []
    for run in fixture.get("forecasts", []):
        run_dt = parse_iso_utc(run["issuedAt"])
        pts = [(parse_iso_utc(p["validAt"]), p) for p in run.get("points", [])]
        pts.sort(key=lambda item: item[0])
        forecast_runs.append((run_dt, pts))
    forecast_runs.sort(key=lambda item: item[0])

    start_dt = parse_iso_utc(start_iso)
    storm_start = start_dt + timedelta(hours=6)
    storm_end = storm_start + timedelta(hours=12)

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for i in range(hours):
        issued_dt = start_dt + timedelta(hours=i)
        filename = f"weather_{loc_id}_{issued_dt.strftime('%Y%m%d%H')}.csv"
        rows = build_cycle_rows(
            location_id=loc_id,
            issued_dt=issued_dt,
            observations=observations,
            forecast_runs=forecast_runs,
            scenario=scenario,
            storm_start=storm_start,
            storm_end=storm_end,
        )
        written.append(write_csv_atomic(out_dir, filename, rows))
        if speed > 0 and i < hours - 1:
            time.sleep(3600.0 / speed)

    return written


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Write hourly weather CSV files for InterSystems SCO File InboundAdapter."
    )
    parser.add_argument("--fixtures", required=True, help="Fixtures directory or JSON file")
    parser.add_argument("--out", required=True, help="Output directory for CSV files")
    parser.add_argument(
        "--scenario",
        required=True,
        choices=("recorded", "storm"),
        help="Weather scenario: recorded or storm",
    )
    parser.add_argument("--start", required=True, help="Start cycle timestamp (ISO UTC)")
    parser.add_argument("--hours", required=True, type=int, help="Number of hourly cycles to write")
    parser.add_argument(
        "--speed",
        type=float,
        default=0.0,
        help="Time multiplier (0 = write all at once; S > 0 sleeps 3600/S seconds between files)",
    )
    parser.add_argument(
        "--location-id",
        default=None,
        help="Override SCO locationId (default: from fixture or LOC-WARE-001)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    written = run_mock(
        fixtures_path=Path(args.fixtures),
        out_dir=Path(args.out),
        scenario=args.scenario,
        start_iso=args.start,
        hours=args.hours,
        speed=args.speed,
        location_id=args.location_id,
    )
    print(f"Wrote {len(written)} CSV file(s) to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
