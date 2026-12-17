"""Bounded read-only adapters for Anton's PR21/22 endpoints; no business calculations."""
import datetime as dt
import hashlib
import threading
import time
import json
import math
import os
import re
from urllib.parse import parse_qsl, quote, urlencode

PREFIX = "/api/hr/v1/northstar/"
OPERATIONS = frozenset(("expiry", "actions", "scenario", "humidity"))

class BadQuery(ValueError):
    pass

def target(path, query):
    op = path.removeprefix(PREFIX)
    if path != PREFIX + op or op not in OPERATIONS:
        raise BadQuery("unknown operation")
    try:
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, max_num_fields=4)
    except ValueError as exc:
        raise BadQuery("invalid query") from exc
    args = dict(pairs)
    if op == "humidity":
        if pairs: raise BadQuery("humidity reads current completed cycle only")
        return op, "/api/hr/humidity/zones", None, {}
    allowed = {"asOf", "productId", "locationId"} if op == "expiry" else {"asOf", "shiftDays"} | ({"supplierId"} if op == "scenario" else set())
    if len(args) != len(pairs) or set(args) - allowed:
        raise BadQuery("unknown or duplicate query parameter")
    date = args.get("asOf", "2026-12-11")
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}( \d{2}:\d{2}:\d{2})?", date):
            raise ValueError
        dt.datetime.fromisoformat(date)
    except ValueError as exc:
        raise BadQuery("invalid asOf") from exc
    args["asOf"] = date
    for key in ("productId", "locationId", "supplierId"):
        if key in args and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", args[key]):
            raise BadQuery("invalid UID")
    if op == "expiry":
        product = args.pop("productId", None)
        if product is None:
            raise BadQuery("productId required")
        return op, "/api/hr/expiry/next-lot/" + quote(product, safe="") + "?" + urlencode(args), product, args
    shift = args.get("shiftDays", "3" if op == "scenario" else "0")
    if not re.fullmatch(r"\d{1,2}", shift) or int(shift) > 30:
        raise BadQuery("shiftDays outside 0..30")
    args["shiftDays"] = str(int(shift))
    return op, "/api/hr/v1/" + op + "?" + urlencode(args), args.get("supplierId"), args

def number(v, negative=False):
    if type(v) not in (int, float) or not math.isfinite(v) or (v < 0 and not negative):
        raise ValueError("invalid native number")
    return v

def text(v):
    if not isinstance(v, str) or not v or len(v) > 512:
        raise ValueError("invalid native text")
    return v

def rows(v):
    if not isinstance(v, list) or len(v) > 10000 or any(not isinstance(x, dict) for x in v):
        raise ValueError("invalid native rows")
    return v

def delta(d):
    for k in ("missedWeekBaskets", "missedWeekValue"):
        number(d[k])
    for k in ("shortBaskets", "shortValue"):
        number(d[k], negative=True)

ZONES = frozenset(("Z-DOCK", "Z-BULK", "Z-PICK", "Z-PACK"))

def count(v):
    if type(v) is not int or v < 0: raise ValueError("invalid native count")
    return v

def validate_humidity(body):
    if not isinstance(body, dict) or body.get("synthetic") is not True or body.get("locationId") != "LOC-WARE-001":
        raise ValueError("unexpected humidity provenance")
    text(body["generatorVersion"])
    stamp = text(body["asOf"])
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", stamp):
        raise ValueError("invalid humidity cycle")
    dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    zones = rows(body["zones"])
    if len(zones) != 4 or {z["zoneId"] for z in zones} != ZONES:
        raise ValueError("unexpected humidity zone identity")
    issues = []
    for z in zones:
        a,w,o = (count(z[k]) for k in ("lotsAlert","lotsWatch","lotsOk"))
        if count(z["lotsAtRisk"]) != a+w or z["status"] != ("alert" if a else "watch" if w else "ok"):
            raise ValueError("inconsistent humidity risk")
        issue_ids = z["openIssueUids"]
        if not isinstance(issue_ids,list) or len(issue_ids)>10000: raise ValueError("invalid issue IDs")
        issues.extend(text(i) for i in issue_ids)
        # The source has native recurring issue workarounds; never present a partial cycle as coherent.
        if len(issue_ids) != a: raise ValueError("inconsistent issue count; cycle not coherent")
        fc = z["forecast48h"]
        n = count(fc["readings"])
        if n:
            if not 0 <= number(fc["maxRH"]) <= 100: raise ValueError("invalid RH")
            number(fc["minMarginC"], negative=True)
        elif fc["maxRH"] is not None or fc["minMarginC"] is not None:
            raise ValueError("unexpected forecast")
        if "current" in z:
            c = z["current"]
            text(c["validAt"])
            if not 0 <= number(c["rh"]) <= 100: raise ValueError("invalid RH")
            for k in ("tempC","dewPointC","marginC"): number(c[k],negative=True)
    if len(set(issues)) != len(issues): raise ValueError("duplicate humidity issue UID")
    return body

def validate(op, body, identity, args):
    if op == "humidity": return validate_humidity(body)
    if not isinstance(body, dict) or dt.datetime.fromisoformat(text(body["asOf"])) != dt.datetime.fromisoformat(args["asOf"]):
        raise ValueError("native asOf mismatch")
    if op == "expiry":
        lot = body["lot"]
        cutoff = dt.datetime.fromisoformat(body["cutoff"])
        if body["productId"] != identity or cutoff != dt.datetime.fromisoformat(args["asOf"]) + dt.timedelta(days=21) or dt.datetime.fromisoformat(lot["expirationDate"]) < cutoff or number(lot["quantity"]) <= 0:
            raise ValueError("ineligible or mismatched lot")
        for key in ("lotId", "siteLocationId", "quantityUom"):
            text(lot[key])
        if args.get("locationId") and lot["siteLocationId"] != args["locationId"]:
            raise ValueError("location mismatch")
    else:
        if type(body["shiftDays"]) is not int or body["shiftDays"] != int(args["shiftDays"]):
            raise ValueError("native shift mismatch")
        if op == "actions":
            a = rows(body["actions"])
            for k in ("lateLines", "impactedLines", "ordersAtRisk", "valueAtRisk"):
                number(body["summary"][k])
            if body["summary"]["lateLines"] != len(a) or len({text(x["id"]) for x in a}) != len(a):
                raise ValueError("native action identity mismatch")
            for x in a:
                for k in ("supplierId", "partId", "purchaseOrderId", "committedDate", "expectedDate", "currency"):
                    text(x[k])
                for k in ("ordersAtRisk", "basketsAtRisk", "valueAtRisk"):
                    number(x[k])
                for item in rows(x["impacted"]):
                    text(item["salesOrderLineId"]); text(item["salesOrderId"])
        elif identity is None:
            a = rows(body["suppliers"])
            if len({text(x["supplierId"]) for x in a}) != len(a):
                raise ValueError("duplicate supplier UID")
            for x in a:
                delta(x["delta"]); number(x["firmOrdersAtRisk"])
        else:
            if body["supplierId"] != identity:
                raise ValueError("supplier mismatch")
            delta(body["delta"]); number(body["firmOrdersAtRisk"])
            for x in rows(body["weeks"]):
                text(x["basketId"]); text(x["weekStart"]); number(x["extraShort"]); number(x["extraValue"])
    return body

def project(path, query, request, product_lookup=None):
    op, route, identity, args = target(path, query)
    status, raw = request(route, allow_missing=True)
    if status == 404:
        # Only a matching typed domain response distinguishes an empty result from a missing route.
        try:
            body = json.loads(raw)
            if op == "expiry" and isinstance(body, dict) and body.get("error") == "no eligible lot" and body.get("productId") == identity and dt.datetime.fromisoformat(body["asOf"]) == dt.datetime.fromisoformat(args["asOf"]) and dt.datetime.fromisoformat(body["cutoff"]) == dt.datetime.fromisoformat(args["asOf"]) + dt.timedelta(days=21) and body.get("locationId") == args.get("locationId"):
                return 404, {"status":"no-eligible-lot","productId":identity,"message":"No eligible lot for the requested product, location and cutoff."}
            if op == "humidity" and isinstance(body,dict) and isinstance(body.get("error"),str) and (body["error"] in ("no weather data", "no completed cycle; run POST /run first") or body["error"].startswith("no completed cycle for asOf ")):
                return 404, {"status":"no-completed-cycle","message":"No completed humidity cycle available."}
        except (ValueError, TypeError, KeyError): pass
        return 404, {"status": "not-found", "message": "No matching result or endpoint unavailable"}
    if status != 200:
        raise RuntimeError("native operation unavailable")
    body = validate(op, json.loads(raw), identity, args)
    if op == "expiry" and product_lookup is not None:
        body["productName"] = product_lookup(identity)
    return 200, {"schema": "northstar.operation.v1", "operation": op, "mode": "native", "source": "SCO", "data": body}

# Cache only the verified version, never a report. Bound freshness and invalidate on failed reads.
_version_lock = threading.Lock()
_version_key = None
_version_until = 0.0

def read_operation(path, query):
    global _version_key, _version_until
    target(path, query)
    from native_report import NativeAdapter
    keys = ("HR_SCO_ORIGIN", "HR_SCO_USER", "HR_SCO_PASSWORD")
    if not all(os.environ.get(k) for k in keys):
        raise RuntimeError("SCO connection unavailable")
    origin,user,password = (os.environ[k] for k in keys)
    adapter = NativeAdapter(origin, "SC", user, password, [])
    key = (adapter.origin, hashlib.sha256((user+"\0"+password).encode()).digest())
    def request(route, allow_missing=False):
        return adapter.request(route, allow_missing=allow_missing, missing_body=allow_missing)
    def product_lookup(uid):
        try:
            status, raw = request(adapter.data_path("products", uid), allow_missing=True)
            if status == 200:
                product = json.loads(raw)
                if product["uid"] == uid: return text(product["name"])
        except (ValueError, RuntimeError, OSError, KeyError, TypeError): pass
        return None
    try:
        with _version_lock:
            if key != _version_key or time.monotonic() >= _version_until:
                status, raw = adapter.request("/api/SC/scdata/v1/backend-version")
                if status != 200 or raw.decode().strip() != "1.7.3":
                    raise RuntimeError("unexpected SCO version")
                _version_key, _version_until = key, time.monotonic()+300
        return project(path, query, request, product_lookup)
    except Exception:
        with _version_lock:
            _version_key, _version_until = None, 0.0
        raise
