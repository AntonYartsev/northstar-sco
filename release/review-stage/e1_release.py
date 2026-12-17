"""Guarded Doc-owned post-setup E1/KPI release orchestration.

Reuses the accepted ingestion/live.py, analytics/supplier-kpi.json, and
native KPI API. Does NOT change SCO accounts, compose, IPM modules,
peer-owned endpoints, or cube definitions. No network activity on import.
"""
import argparse
import getpass
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ingestion"))
sys.path.insert(0, str(ROOT / "analytics"))

from live import NativeAdapter  # noqa: E402
from portable import CONTRACT, read_dataset  # noqa: E402

KPI = ROOT / "analytics" / "supplier-kpi.json"
KPI_DEFINITIONS = "/api/SC/scbi/v1/kpi/definitions"
EXPECTED_ROWS = 30938


def source_inventory(root=ROOT):
    """Verify existing, qualified source sockets without inventing replacements."""
    required = [
        root / "ingestion/live.py",
        root / "ingestion/contracts.json",
        root / "analytics/supplier-kpi.json",
        root / "analytics/consumer.py",
        root / "analytics/check_canonical.py",
        root / "release/review-stage/build.py",
    ]
    missing = [str(p.relative_to(root)) for p in required if not p.is_file()]
    if missing:
        raise RuntimeError("existing source sockets missing: " + ", ".join(missing))
    definition = json.loads((root / "analytics/supplier-kpi.json").read_text(encoding="utf-8-sig"))
    if (
        definition.get("name") != "HRSupplierOnTime"
        or definition.get("type") != "DeepSee"
        or definition.get("issueKpi") is not False
        or definition.get("deepseeKpiSpec", {}).get("namespace") != "SC"
        or definition["deepseeKpiSpec"].get("cube") != "SupplyShipmentCube"
    ):
        raise RuntimeError("unexpected supplier KPI definition; no implicit rewrite")
    return definition


def subset_matches(actual, expected):
    """Server may add metadata; every authored field must remain identical."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and subset_matches(actual[key], value)
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            subset_matches(have, want) for have, want in zip(actual, expected)
        )
    return type(actual) is type(expected) and actual == expected


def inspect_kpi(adapter, definition):
    path = KPI_DEFINITIONS + "/" + definition["name"]
    status, raw = adapter.request(path, allow_missing=True)
    if status == 404:
        return False
    if status != 200:
        raise RuntimeError("unexpected native KPI definition lookup response")
    try:
        saved = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise RuntimeError("invalid saved KPI definition") from exc
    if not subset_matches(saved, definition):
        raise RuntimeError("existing KPI differs from reviewed definition; no overwrite")
    return True


def ensure_kpi(adapter, definition, *, apply=False):
    """Only create when demonstrably absent; never PUT or replace an existing KPI."""
    if inspect_kpi(adapter, definition):
        return "verified-existing"
    if not apply:
        return "absent"
    status, _ = adapter.request(KPI_DEFINITIONS, method="POST", body=definition)
    if status not in (200, 201):
        raise RuntimeError("unexpected native KPI creation status")
    if not inspect_kpi(adapter, definition):
        raise RuntimeError("KPI creation was not verified by subsequent GET")
    return "created"


def canonical_counts(adapter, rows):
    """Validate every native table count against the *pinned* 17-CSV contract."""
    result = {}
    for entity in CONTRACT["order"]:
        table = CONTRACT["entities"][entity]["class"]
        records = adapter.sql("SELECT COUNT(*) AS RowCount FROM SC_Data." + table, [])
        if len(records) != 1 or not isinstance(records[0], dict):
            raise RuntimeError("native SQL count unavailable for " + entity)
        found = {k.lower(): v for k, v in records[0].items()}
        try:
            count = int(found["rowcount"])
        except (KeyError, ValueError, TypeError) as exc:
            raise RuntimeError("unparseable native count for " + entity) from exc
        expected = len(rows[entity])
        if count != expected:
            raise RuntimeError("pinned count mismatch for " + entity +
                               ": got " + str(count) + ", expected " + str(expected))
        result[entity] = count
    return result


def verify_supplier(adapter):
    """Use the existing native read projection, never a second KPI calculation."""
    from consumer import supplier_projection

    report = supplier_projection(adapter.request)
    suppliers = report["suppliers"]
    total_on = sum(row["onTime"] for row in suppliers)
    total_base = sum(row["eligible"] for row in suppliers)
    if len(suppliers) != 6 or (total_on, total_base) != (994, 1667):
        raise RuntimeError("canonical full-data supplier KPI mismatch")
    return {"supplierGroups": len(suppliers), "onTime": total_on, "eligible": total_base}


def credentials(prompt):
    user, password = os.environ.get("HR_SCO_USER"), os.environ.get("HR_SCO_PASSWORD")
    if prompt:
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            raise RuntimeError("interactive local terminal required for hidden credentials")
        user = input("SCO account: ").strip()
        password = getpass.getpass("SCO password (hidden): ")
    if not user or not password:
        raise RuntimeError("authorized account needed: use --prompt-credentials or "
                           "secure HR_SCO_USER/HR_SCO_PASSWORD environment")
    return user, password


def run_loader(dataset, origin, target_id, receipts, user, password):
    """Delegate all data writes and receipt policy to the accepted loader."""
    command = [sys.executable, str(ROOT / "ingestion/live.py"), str(dataset),
               "--origin", origin, "--target-id", target_id, "--receipts", str(receipts),
               "--max-rows", str(EXPECTED_ROWS), "--apply"]
    env = os.environ.copy()
    env["HR_SCO_USER"], env["HR_SCO_PASSWORD"] = user, password
    subprocess.run(command, check=True, env=env, timeout=2400)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-check", action="store_true",
                        help="verify local source sockets only; no dataset or network")
    parser.add_argument("--dataset", type=pathlib.Path)
    parser.add_argument("--origin")
    parser.add_argument("--target-id")
    parser.add_argument("--receipts", type=pathlib.Path)
    parser.add_argument("--prompt-credentials", action="store_true")
    parser.add_argument("--apply", action="store_true",
                        help="explicitly authorize existing E1 loader and absent-only KPI POST")
    parser.add_argument("--kpi-only", action="store_true",
                        help="skip accepted E1 loader on already FULLY loaded target")
    args = parser.parse_args(argv)

    definition = source_inventory()
    if args.source_check:
        if args.apply or args.kpi_only:
            parser.error("--source-check cannot mutate or run a live stage")
        print(json.dumps({"status": "SOURCE_PASS", "nativeRuntime": "NOT_RUN",
                          "supplierKpi": definition["name"]}))
        return
    if not args.dataset or not args.origin or not args.target_id or not args.receipts:
        parser.error("explicit dataset, origin, target-id and private receipts required")
    if args.kpi_only and not args.apply:
        parser.error("--kpi-only requires --apply")
    rows, _ = read_dataset(args.dataset)
    if sum(len(rows[entity]) for entity in CONTRACT["order"]) != EXPECTED_ROWS:
        raise RuntimeError("unexpected pinned dataset count")
    adapter_identity = NativeAdapter(args.origin, "SC", "", "", []).identity
    if args.target_id != adapter_identity:
        parser.error("explicit target identity mismatch")
    if not args.apply:
        print(json.dumps({"status": "PLAN_ONLY", "nativeRuntime": "NOT_RUN",
                          "sourceRows": EXPECTED_ROWS, "supplierKpi": definition["name"],
                          "stages": ["supported operator account", "guarded E1 load",
                                     "native 17-table count gate", "absent-only KPI create",
                                     "native six-supplier verification"],
                          "limitations": "SCO setup/IPM/peer installers and cube refresh "
                                         "remain separate reviewed release steps"}))
        return

    user, password = credentials(args.prompt_credentials)
    adapter = NativeAdapter(args.origin, "SC", user, password, [])
    try:
        adapter.preflight(CONTRACT["order"])
    except RuntimeError as exc:
        if "HTTP 401" in str(exc) or "HTTP 403" in str(exc):
            raise RuntimeError(
                "native authorization failed. Complete SCO-supported first-start "
                "password change and provision least-privilege Data API + SQL rights "
                "in the approved operator environment; no account bypass attempted"
            ) from None
        raise
    if not args.kpi_only:
        run_loader(args.dataset, args.origin, args.target_id, args.receipts, user, password)
    count_map = canonical_counts(adapter, rows)
    action = ensure_kpi(adapter, definition, apply=True)
    measured = verify_supplier(adapter)
    print(json.dumps({"status": "E1_KPI_NATIVE_PASS", "sourceRows": sum(count_map.values()),
                      "kpiAction": action, **measured,
                      "limitations": "Integrated IPM/peer installs, cube refresh, "
                                     "Power BI and connected UI remain separate gates"}))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError,
            subprocess.TimeoutExpired) as exc:
        print("E1/KPI release blocked: " + type(exc).__name__ + ": " + str(exc),
              file=sys.stderr)
        raise SystemExit(1)
