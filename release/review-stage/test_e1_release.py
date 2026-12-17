"""Offline guards for Doc's accepted E1/native KPI integration socket.

No Docker, native SCO, credentials, network requests, or mutable datasets used.
"""
import contextlib
import io
import json
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import e1_release as r


def definition():
    return r.source_inventory()


class KpiAdapter:
    def __init__(self, saved=None, fail_post=False):
        self.saved = saved
        self.fail_post = fail_post
        self.posts = 0

    def request(self, path, method="GET", body=None, allow_missing=False):
        if path == r.KPI_DEFINITIONS + "/HRSupplierOnTime" and method == "GET":
            if self.saved is None:
                assert allow_missing
                return 404, b""
            return 200, json.dumps(self.saved).encode()
        if path == r.KPI_DEFINITIONS and method == "POST":
            self.posts += 1
            if self.fail_post:
                return 500, b""
            self.saved = body.copy()
            return 201, b"{}"
        raise AssertionError("Unexpected native API: " + method + " " + path)


class ReleaseSourceTests(unittest.TestCase):
    def test_source_inventory_uses_existing_kpi(self):
        self.assertEqual(definition()["name"], "HRSupplierOnTime")
        self.assertEqual(definition()["deepseeKpiSpec"]["cube"], "SupplyShipmentCube")

    def test_source_check_is_offline(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            r.main(["--source-check"])
        self.assertEqual(json.loads(output.getvalue())["nativeRuntime"], "NOT_RUN")

    def test_inventory_missing_source_fails_closed(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "source sockets missing"):
                r.source_inventory(pathlib.Path(tmp))

    def test_subset_identity_rejects_wrong_conditions_or_missing(self):
        data = definition()
        self.assertTrue(r.subset_matches({**data, "generatedId": 8}, data))
        wrong = json.loads(json.dumps(data))
        wrong["deepseeKpiSpec"]["cube"] = "WrongCube"
        self.assertFalse(r.subset_matches(wrong, data))
        wrong = json.loads(json.dumps(data))
        del wrong["issueKpi"]
        self.assertFalse(r.subset_matches(wrong, data))

    def test_kpi_first_install_then_idempotent(self):
        adapter = KpiAdapter()
        wanted = definition()
        self.assertEqual(r.ensure_kpi(adapter, wanted), "absent")
        self.assertEqual(adapter.posts, 0)
        self.assertEqual(r.ensure_kpi(adapter, wanted, apply=True), "created")
        self.assertEqual(r.ensure_kpi(adapter, wanted, apply=True), "verified-existing")
        self.assertEqual(adapter.posts, 1)

    def test_kpi_conflicting_existing_never_overwrites(self):
        wrong = json.loads(json.dumps(definition()))
        wrong["deepseeKpiSpec"]["cube"] = "DifferentCube"
        adapter = KpiAdapter(saved=wrong)
        with self.assertRaisesRegex(RuntimeError, "existing KPI differs"):
            r.ensure_kpi(adapter, definition(), apply=True)
        self.assertEqual(adapter.posts, 0)

    def test_kpi_failed_post_never_claims_success(self):
        with self.assertRaisesRegex(RuntimeError, "unexpected native KPI creation"):
            r.ensure_kpi(KpiAdapter(fail_post=True), definition(), apply=True)

    def test_canonical_17_table_counts(self):
        sizes = {name: i + 1 for i, name in enumerate(r.CONTRACT["order"])}
        rows = {name: [None] * size for name, size in sizes.items()}
        reverse = {r.CONTRACT["entities"][name]["class"]: size for name, size in sizes.items()}
        class FakeSQL:
            def __init__(self, bad=None):
                self.bad = bad
            def sql(self, query, args):
                table = query.split("SC_Data.", 1)[1]
                count = reverse[table] + (1 if table == self.bad else 0)
                return [{"RowCount": str(count)}]
        self.assertEqual(r.canonical_counts(FakeSQL(), rows), sizes)
        with self.assertRaisesRegex(RuntimeError, "pinned count mismatch"):
            r.canonical_counts(FakeSQL(next(iter(reverse))), rows)

    def test_canonical_read_projection_not_independent_recomputation(self):
        counts = [(169, 304), (165, 292), (185, 276), (160, 259), (153, 267), (162, 269)]
        class NativeFake:
            def request(self, path, **kw):
                if "/suppliers?" in path:
                    return 200, json.dumps([{"uid": "SUP-%04d" % (i + 1), "name": "Vendor" + str(i)}
                                            for i in range(6)]).encode()
                if "/kpi/values/HRSupplierOnTime" in path:
                    return 200, json.dumps({"kpiName": "HRSupplierOnTime",
                        "expandDimension": "supplier",
                        "values": [{"label": "Vendor" + str(i), "value": float(100*on/base),
                                    "details": {"rawValue": on, "baseValue": base}}
                                   for i, (on, base) in enumerate(counts)]}).encode()
                raise AssertionError(path)
        self.assertEqual(r.verify_supplier(NativeFake()),
                         {"supplierGroups": 6, "onTime": 994, "eligible": 1667})

    def test_loader_delegates_to_existing_file_and_hides_secret(self):
        with mock.patch.object(r.subprocess, "run") as run:
            r.run_loader(pathlib.Path("/data"), "http://127.0.0.1:52774",
                         "http://127.0.0.1:52774/SC/1.7.3",
                         pathlib.Path("/receipts"), "operator", "secret!")
        args, kw = run.call_args
        command = args[0]
        self.assertEqual(pathlib.Path(command[1]).parts[-2:], ("ingestion", "live.py"))
        self.assertIn("--apply", command)
        self.assertIn("--max-rows", command)
        self.assertNotIn("secret!", " ".join(command))
        self.assertEqual(kw["env"]["HR_SCO_PASSWORD"], "secret!")

    def test_kpi_only_never_invokes_loader(self):
        rows = {name: [] for name in r.CONTRACT["order"]}
        rows[r.CONTRACT["order"][0]] = [None] * r.EXPECTED_ROWS
        class FakeNative:
            def __init__(self, *args):
                self.identity = "http://127.0.0.1:52774/SC/1.7.3"
            def preflight(self, entities):
                return
        output = io.StringIO()
        args = ["--dataset", "/pinned", "--origin", "http://127.0.0.1:52774",
                "--target-id", "http://127.0.0.1:52774/SC/1.7.3",
                "--receipts", "/private/receipts", "--apply", "--kpi-only"]
        with mock.patch.object(r, "read_dataset", return_value=(rows, None)), \
             mock.patch.object(r, "NativeAdapter", FakeNative), \
             mock.patch.object(r, "credentials", return_value=("operator", "secret")), \
             mock.patch.object(r, "canonical_counts", return_value={"locations": r.EXPECTED_ROWS}), \
             mock.patch.object(r, "ensure_kpi", return_value="verified-existing"), \
             mock.patch.object(r, "verify_supplier", return_value={
                 "supplierGroups": 6, "onTime": 994, "eligible": 1667}), \
             mock.patch.object(r, "run_loader") as loader, \
             contextlib.redirect_stdout(output):
            r.main(args)
        loader.assert_not_called()
        self.assertEqual(json.loads(output.getvalue())["status"], "E1_KPI_NATIVE_PASS")

    def test_first_start_401_blocks_before_any_writes(self):
        rows = {name: [] for name in r.CONTRACT["order"]}
        rows[r.CONTRACT["order"][0]] = [None] * r.EXPECTED_ROWS
        class FakeNative:
            def __init__(self, *args):
                self.identity = "http://127.0.0.1:52774/SC/1.7.3"
            def preflight(self, entities):
                raise RuntimeError("native request HTTP 401")
        with mock.patch.object(r, "read_dataset", return_value=(rows, None)), \
             mock.patch.object(r, "NativeAdapter", FakeNative), \
             mock.patch.object(r, "credentials", return_value=("operator", "secret")), \
             mock.patch.object(r, "run_loader") as loader, \
             mock.patch.object(r, "ensure_kpi") as installer:
            with self.assertRaisesRegex(RuntimeError, "native authorization failed"):
                r.main(["--dataset", "/pinned", "--origin", "http://127.0.0.1:52774",
                    "--target-id", "http://127.0.0.1:52774/SC/1.7.3",
                    "--receipts", "/private/receipts", "--apply"])
        loader.assert_not_called()
        installer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
