#!/usr/bin/env python3
"""Unit tests for Holiday Rush weather mock."""

from __future__ import annotations

import csv
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mock

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
START_ISO = "2026-12-05T00:00:00Z"
FILENAME_RE = re.compile(r"^weather_LOC-WARE-001_\d{10}\.csv$")
ISO_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
ONE_DECIMAL_RE = re.compile(r"^-?\d+\.\d$")


class TestWeatherMock(unittest.TestCase):
    def test_file_names_header_columns_and_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            written = mock.run_mock(
                fixtures_path=FIXTURES_DIR,
                out_dir=out_dir,
                scenario="recorded",
                start_iso=START_ISO,
                hours=24,
                speed=0,
            )
            self.assertEqual(len(written), 24)
            files = sorted(out_dir.iterdir())
            self.assertEqual(len(files), 24)

            expected_header = [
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

            for path in files:
                self.assertRegex(path.name, FILENAME_RE)
                with path.open("r", encoding="utf-8", newline="") as fh:
                    rows = list(csv.reader(fh))
                self.assertGreater(len(rows), 1)
                self.assertEqual(rows[0], expected_header)

                kinds = set()
                for row in rows[1:]:
                    self.assertEqual(len(row), 9)
                    loc_id, valid_at, kind, issued_at, temp_s, rh_s, dew_s, source, scenario = row
                    self.assertEqual(loc_id, "LOC-WARE-001")
                    self.assertRegex(valid_at, ISO_UTC_RE)
                    self.assertIn(kind, ("observation", "forecast"))
                    kinds.add(kind)
                    self.assertRegex(issued_at, ISO_UTC_RE)
                    self.assertRegex(temp_s, ONE_DECIMAL_RE)
                    self.assertRegex(rh_s, ONE_DECIMAL_RE)
                    self.assertRegex(dew_s, ONE_DECIMAL_RE)

                    temp_c = float(temp_s)
                    rh_pct = float(rh_s)
                    dew_c = float(dew_s)
                    self.assertGreaterEqual(temp_c, -50.0)
                    self.assertLessEqual(temp_c, 60.0)
                    self.assertGreaterEqual(rh_pct, 0.0)
                    self.assertLessEqual(rh_pct, 100.0)
                    self.assertLessEqual(dew_c, temp_c)
                    self.assertEqual(source, "iem-kmdt")
                    self.assertEqual(scenario, "recorded")

                self.assertEqual(kinds, {"observation", "forecast"})

    def test_storm_window_rh_at_least_90_in_obs_and_forecasts(self) -> None:
        start_dt = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)
        storm_start = start_dt + timedelta(hours=6)
        storm_end = storm_start + timedelta(hours=12)

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            mock.run_mock(
                fixtures_path=FIXTURES_DIR,
                out_dir=out_dir,
                scenario="storm",
                start_iso=START_ISO,
                hours=24,
                speed=0,
            )

            storm_obs_count = 0
            storm_fcst_count = 0

            for path in sorted(out_dir.glob("*.csv")):
                with path.open("r", encoding="utf-8", newline="") as fh:
                    reader = csv.DictReader(fh)
                    for row in reader:
                        self.assertEqual(row["scenario"], "storm")
                        valid_dt = mock.parse_iso_utc(row["validAt"])
                        rh_pct = float(row["relativeHumidityPct"])
                        self.assertGreaterEqual(rh_pct, 0.0)
                        self.assertLessEqual(rh_pct, 100.0)

                        if storm_start <= valid_dt < storm_end:
                            self.assertGreaterEqual(
                                rh_pct,
                                90.0,
                                f"Expected RH >= 90 in storm window at {row['validAt']} ({row['kind']}), got {rh_pct}",
                            )
                            self.assertLessEqual(rh_pct, 98.0)
                            self.assertEqual(row["source"], "scenario-storm")
                            if row["kind"] == "observation":
                                storm_obs_count += 1
                            else:
                                storm_fcst_count += 1
                        else:
                            self.assertEqual(row["source"], "iem-kmdt")

            self.assertGreater(storm_obs_count, 0)
            self.assertGreater(storm_fcst_count, 0)

    def test_determinism_identical_bytes(self) -> None:
        for scenario in ("recorded", "storm"):
            with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
                dir1 = Path(tmp1)
                dir2 = Path(tmp2)
                mock.run_mock(FIXTURES_DIR, dir1, scenario, START_ISO, hours=24, speed=0)
                mock.run_mock(FIXTURES_DIR, dir2, scenario, START_ISO, hours=24, speed=0)

                files1 = sorted(p.name for p in dir1.iterdir())
                files2 = sorted(p.name for p in dir2.iterdir())
                self.assertEqual(files1, files2)
                for name in files1:
                    self.assertEqual(
                        (dir1 / name).read_bytes(),
                        (dir2 / name).read_bytes(),
                        f"Byte mismatch for {scenario}/{name}",
                    )

    def test_missing_rh_computed_via_magnus(self) -> None:
        temp_c, dew_c, rh_pct = mock.normalize_record(
            {"temperatureC": 10.0, "dewPointC": 10.0}
        )
        self.assertEqual(temp_c, 10.0)
        self.assertEqual(dew_c, 10.0)
        self.assertEqual(rh_pct, 100.0)

        _, _, rh_dry = mock.normalize_record(
            {"temperatureC": 20.0, "dewPointC": 10.0, "relativeHumidityPct": None}
        )
        self.assertGreater(rh_dry, 50.0)
        self.assertLess(rh_dry, 55.0)


if __name__ == "__main__":
    unittest.main()
