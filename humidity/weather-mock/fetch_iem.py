#!/usr/bin/env python3
"""Fetch recorded ASOS observations and NBS MOS forecasts from Iowa Environmental Mesonet (IEM).

Outputs normalized, commit-friendly JSON fixtures for the Holiday Rush weather mock.
Python 3 stdlib only.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ASOS_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
MOS_URL = "https://mesonet.agron.iastate.edu/api/1/mos.json"

DEFAULT_ASOS_STATION = "MDT"
DEFAULT_MOS_STATION = "KMDT"
DEFAULT_LOCATION_ID = "LOC-WARE-001"
FIXTURE_FILENAME = "iem_kmdt.json"

# Magnus formula constants (Alduchov & Eskridge 1996)
MAGNUS_A = 17.625
MAGNUS_B = 243.04


def f_to_c(temp_f: float) -> float:
    return (temp_f - 32.0) * 5.0 / 9.0


def compute_rh_pct(temp_c: float, dew_point_c: float) -> float:
    """Compute relative humidity (%) from temperature and dew point in Celsius."""
    td = min(dew_point_c, temp_c)
    num = math.exp((MAGNUS_A * td) / (MAGNUS_B + td))
    den = math.exp((MAGNUS_A * temp_c) / (MAGNUS_B + temp_c))
    rh = 100.0 * (num / den)
    return max(0.0, min(100.0, rh))


def format_iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iem_timestamp(raw: str) -> datetime:
    """Parse IEM timestamp formats like '2026-12-01 00:56' or '2026-12-05T18:00:00.000'."""
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"Unrecognized IEM timestamp: {raw!r}")


def http_get_text(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "HolidayRush-WeatherMock/1.0 (InterSystems SCO Contest)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8")


def fetch_observations(station: str, start_date: date, end_date: date) -> list[dict]:
    """Download ASOS observations from start_date through end_date (inclusive)."""
    # IEM ASOS year2/month2/day2 is exclusive at 00:00 UTC of that date.
    end_excl = end_date + timedelta(days=1)
    params = [
        ("station", station),
        ("data", "tmpf"),
        ("data", "dwpf"),
        ("data", "relh"),
        ("year1", str(start_date.year)),
        ("month1", str(start_date.month)),
        ("day1", str(start_date.day)),
        ("year2", str(end_excl.year)),
        ("month2", str(end_excl.month)),
        ("day2", str(end_excl.day)),
        ("tz", "Etc/UTC"),
        ("format", "onlycomma"),
        ("missing", "empty"),
    ]
    url = f"{ASOS_URL}?{urllib.parse.urlencode(params)}"
    body = http_get_text(url)

    rows: list[dict] = []
    reader = csv.DictReader(io.StringIO(body))
    for row in reader:
        tmp_s = (row.get("tmpf") or "").strip()
        dwp_s = (row.get("dwpf") or "").strip()
        if not tmp_s or not dwp_s:
            continue
        try:
            temp_c = round(f_to_c(float(tmp_s)), 1)
            dew_c = round(f_to_c(float(dwp_s)), 1)
        except ValueError:
            continue
        if dew_c > temp_c:
            dew_c = temp_c

        relh_s = (row.get("relh") or "").strip()
        if relh_s:
            try:
                rh = round(max(0.0, min(100.0, float(relh_s))), 1)
            except ValueError:
                rh = round(compute_rh_pct(temp_c, dew_c), 1)
        else:
            rh = round(compute_rh_pct(temp_c, dew_c), 1)

        valid_dt = parse_iem_timestamp(row["valid"])
        rows.append(
            {
                "validAt": format_iso_utc(valid_dt),
                "temperatureC": temp_c,
                "dewPointC": dew_c,
                "relativeHumidityPct": rh,
            }
        )

    rows.sort(key=lambda r: r["validAt"])
    return rows


def fetch_forecasts(station: str, start_date: date, end_date: date) -> list[dict]:
    """Download 6-hourly NBS MOS forecast runs from start_date 00Z through end_date 18Z."""
    runs: list[dict] = []
    cur = datetime(start_date.year, start_date.month, start_date.day, 0, 0, tzinfo=timezone.utc)
    end_dt = datetime(end_date.year, end_date.month, end_date.day, 18, 0, tzinfo=timezone.utc)

    while cur <= end_dt:
        runtime_param = cur.strftime("%Y-%m-%dT%H:%MZ")
        params = urllib.parse.urlencode(
            {"station": station, "model": "NBS", "runtime": runtime_param}
        )
        url = f"{MOS_URL}?{params}"
        try:
            payload = json.loads(http_get_text(url))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                print(f"Warning: no NBS MOS run for {runtime_param} (404)", file=sys.stderr)
                cur += timedelta(hours=6)
                continue
            raise

        points: list[dict] = []
        for item in payload.get("data", []):
            tmp_val = item.get("tmp")
            dpt_val = item.get("dpt")
            ftime_raw = item.get("ftime_utc") or item.get("ftime")
            if tmp_val is None or dpt_val is None or not ftime_raw:
                continue
            temp_c = round(f_to_c(float(tmp_val)), 1)
            dew_c = round(f_to_c(float(dpt_val)), 1)
            if dew_c > temp_c:
                dew_c = temp_c
            rh = round(compute_rh_pct(temp_c, dew_c), 1)
            valid_dt = parse_iem_timestamp(str(ftime_raw))
            points.append(
                {
                    "validAt": format_iso_utc(valid_dt),
                    "temperatureC": temp_c,
                    "dewPointC": dew_c,
                    "relativeHumidityPct": rh,
                }
            )

        if points:
            points.sort(key=lambda p: p["validAt"])
            runs.append(
                {
                    "issuedAt": format_iso_utc(cur),
                    "points": points,
                }
            )
        cur += timedelta(hours=6)

    runs.sort(key=lambda r: r["issuedAt"])
    return runs


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch IEM ASOS observations and NBS MOS forecasts into normalized fixture JSON."
    )
    parser.add_argument("--start", required=True, help="Start date inclusive (YYYY-MM-DD)")
    parser.add_argument("--end", required=True, help="End date inclusive (YYYY-MM-DD)")
    parser.add_argument("--out", required=True, help="Output fixtures directory")
    parser.add_argument("--asos-station", default=DEFAULT_ASOS_STATION, help="ASOS station code (default: MDT)")
    parser.add_argument("--mos-station", default=DEFAULT_MOS_STATION, help="MOS station code (default: KMDT)")
    parser.add_argument("--location-id", default=DEFAULT_LOCATION_ID, help="SCO locationId (default: LOC-WARE-001)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    start_date = date.fromisoformat(args.start)
    end_date = date.fromisoformat(args.end)
    if end_date < start_date:
        print("Error: --end must be >= --start", file=sys.stderr)
        return 2

    observations = fetch_observations(args.asos_station, start_date, end_date)
    forecasts = fetch_forecasts(args.mos_station, start_date, end_date)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / FIXTURE_FILENAME

    fixture = {
        "credit": "Iowa Environmental Mesonet, Iowa State University",
        "locationId": args.location_id,
        "station": args.mos_station,
        "source": "iem-kmdt",
        "start": args.start,
        "end": args.end,
        "observations": observations,
        "forecasts": forecasts,
    }

    out_path.write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {out_path} ({len(observations)} observations, {len(forecasts)} forecast runs)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
