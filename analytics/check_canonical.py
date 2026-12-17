"""Read-only canonical KPI gate against pinned source counts. No data mutations."""
import argparse
import json
from pathlib import Path
from native_report import read_native_projection
from supplier_reference import reference
from reports import supplier_report

def compare(native, oracle):
    rows = supplier_report(native, "native")["rows"]
    expected = {r["supplierId"]:r for r in oracle["suppliers"]}
    if {r["supplierId"] for r in rows} != set(expected):
        raise ValueError("supplier coverage mismatch")
    for row in rows:
        want = expected[row["supplierId"]]
        if (row["onTime"],row["eligible"],row["preciseRatioPct"]) != (want["onTime"],want["eligible"],want["onTimePct"]):
            raise ValueError("supplier count or ratio mismatch: "+row["supplierId"])
    return {"status":"PASS","supplierGroups":len(rows),"onTime":sum(r["onTime"] for r in rows),
            "eligible":sum(r["eligible"] for r in rows),"sourceAsOf":oracle["asOf"],
            "limitation":"KPI count comparison only; not a historical query, full ingestion or dashboard deployment proof"}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("dataset",type=Path);a=p.parse_args()
    try:
        print(json.dumps(compare(read_native_projection(),reference(a.dataset))))
    except (ValueError,RuntimeError,OSError,KeyError,TypeError) as exc:
        print(json.dumps({"status":"BLOCKED_OR_FAILED","reason":type(exc).__name__}))
        raise SystemExit(1)
