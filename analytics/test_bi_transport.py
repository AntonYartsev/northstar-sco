"""Fixture-only transport parity for the shared native report; no SCO calls."""
import csv
import io
import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from local_analytics import API, CSV_API, handler
from reports import supplier_report


class BiTransportTests(unittest.TestCase):
    def setUp(self):
        self.mode = "native"
        self.fail = False
        self.calls = 0
        self.rows = [
            {"supplierId": "S1", "supplierName": "A, Supplier", "onTime": 1,
             "eligible": 3, "onTimePct": 34, "preciseOnTimePct": 100 / 3},
            {"supplierId": "S2", "supplierName": "=Unsafe label", "onTime": 2,
             "eligible": 2, "onTimePct": 100, "preciseOnTimePct": 100},
            {"supplierId": "S3", "supplierName": "Unavailable", "onTime": None,
             "eligible": None, "onTimePct": None, "preciseOnTimePct": None},
        ]

        def fixture():
            self.calls += 1
            if self.fail:
                raise RuntimeError("fixture failure")
            doc = supplier_report({"source": "native SCO Business KPI", "asOf": None,
                                   "suppliers": self.rows}, "native")
            doc["mode"] = self.mode
            return doc

        self.server = HTTPServer(("127.0.0.1", 0), handler(fixture))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def get(self, path, headers=None, method="GET"):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request(method, path, headers=headers or {})
            res = conn.getresponse()
            return res.status, dict(res.getheaders()), res.read()
        finally:
            conn.close()

    def test_json_csv_projection_parity(self):
        status, _, raw = self.get(API)
        self.assertEqual(status, 200)
        doc = json.loads(raw)
        status, headers, raw = self.get(CSV_API)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(headers["Cache-Control"], "no-store")
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual(len(rows), len(doc["rows"]))
        for row, source in zip(rows, doc["rows"]):
            for key in ("reportId", "schema", "classification", "mode"):
                self.assertEqual(row[key], doc[key])
            for key in ("supplierId", "onTime", "eligible", "nativeReportedPct", "preciseRatioPct"):
                self.assertEqual(row[key], "" if source[key] is None else str(source[key]))
        self.assertEqual(rows[0]["supplierName"], "A, Supplier")
        self.assertEqual(rows[1]["supplierName"], "'=Unsafe label")
        self.assertEqual(rows[2]["eligible"], "")
        self.assertEqual(rows[2]["preciseRatioPct"], "")
        self.assertEqual(sum(int(r["onTime"]) for r in rows[:2]) /
                         sum(int(r["eligible"]) for r in rows[:2]), 0.6)

    def test_csv_failure_and_wrong_mode_have_no_rows(self):
        self.fail = True
        status, headers, raw = self.get(CSV_API)
        self.assertEqual(status, 503)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertNotIn("rows", json.loads(raw))
        self.fail = False
        self.mode = "reference"
        self.assertEqual(self.get(CSV_API)[0], 503)

    def test_csv_inherits_scope_guards(self):
        self.assertEqual(self.get(CSV_API, {"Host": "example.com"})[0], 400)
        self.assertEqual(self.get(CSV_API, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.get(CSV_API, method="POST")[0], 405)
        self.assertEqual(self.calls, 0)


if __name__ == "__main__":
    unittest.main()
