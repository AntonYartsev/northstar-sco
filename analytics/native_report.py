"""Shared authenticated, read-only SCO supplier projection."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
from live import NativeAdapter
from consumer import supplier_projection
from reports import supplier_report

def read_native_projection():
    keys = ("HR_SCO_ORIGIN", "HR_SCO_USER", "HR_SCO_PASSWORD")
    if not all(os.environ.get(k) for k in keys):
        raise RuntimeError("SCO connection unavailable")
    adapter = NativeAdapter(os.environ[keys[0]], "SC", os.environ[keys[1]], os.environ[keys[2]], [])
    status, body = adapter.request("/api/SC/scdata/v1/backend-version")
    if status != 200 or body.decode().strip() != "1.7.3":
        raise RuntimeError("unexpected SCO version")
    return supplier_projection(adapter.request)

def read_native_report():
    return supplier_report(read_native_projection(), "native")
