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
OPERATIONS = frozenset(("expiry", "actions", "scenario", "humidity", "humidity-compare", "brief", "catalog"))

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
    if op == "humidity-compare":
        allowed = {"baseline", "target"}
        if len(args) != len(pairs) or set(args) - allowed:
            raise BadQuery("unknown or duplicate query parameter")
        base_ts = args.get("baseline", "2026-12-11T06:00:00Z")
        tgt_ts = args.get("target", "2026-12-11T12:00:00Z")
        for ts in (base_ts, tgt_ts):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", ts):
                raise BadQuery("invalid ISO UTC timestamp")
            try:
                dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except ValueError as exc:
                raise BadQuery("invalid ISO UTC timestamp") from exc
        return op, "/api/hr/humidity/zones", None, {"baseline": base_ts, "target": tgt_ts}
    if op == "catalog":
        if pairs: raise BadQuery("catalog accepts no query parameters")
        return op, "/api/SC/scdata/v1/products", None, {}
    if op == "brief":
        allowed = {"asOf"}
    else:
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
    if op == "brief":
        args["shiftDays"] = "0"
        return op, "/api/hr/v1/actions?" + urlencode(args), None, args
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

def validate_humidity(body, allow_historical=False):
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
        if "openIssueUids" in z or not allow_historical or body.get("current") is True:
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

def _extract_catalog_items(raw, limit):
    parsed = json.loads(raw)
    if isinstance(parsed, dict):
        items = parsed.get("items") if isinstance(parsed.get("items"), list) else parsed.get("data")
    else:
        items = parsed
    if not isinstance(items, list):
        raise ValueError("invalid catalog payload")
    seen = set()
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        uid = item.get("uid")
        if not isinstance(uid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", uid) or uid in seen:
            continue
        seen.add(uid)
        raw_name = item.get("name") or item.get("description") or uid
        name = raw_name.strip()[:120] if isinstance(raw_name, str) and raw_name.strip() else uid
        out.append({"uid": uid, "name": name})
        if len(out) >= limit:
            break
    out.sort(key=lambda x: x["uid"])
    return out

def project_catalog(request):
    entities = (("products", 200), ("suppliers", 100), ("locations", 100))
    result = {}
    ok_count = 0
    for name, limit in entities:
        status, raw = request(f"/api/SC/scdata/v1/{name}?pageSize={limit}", allow_missing=True)
        if status == 200:
            result[name] = _extract_catalog_items(raw, limit)
            ok_count += 1
        else:
            result[name] = []
    if ok_count == 0:
        raise RuntimeError("native catalog unavailable")
    return 200, {"schema": "northstar.operation.v1", "operation": "catalog", "mode": "native", "source": "SCO", "data": result}

def project_brief(args, request, supplier_report_fn=None):
    code, actions_resp = project(PREFIX + "actions", urlencode(args), request)
    if code != 200:
        raise RuntimeError("native actions unavailable")
    actions_data = actions_resp["data"]
    summary = actions_data["summary"]
    actions_list = actions_data["actions"]
    currencies = sorted({a["currency"] for a in actions_list if a.get("currency")})
    inbound = {
        "lateLines": summary["lateLines"],
        "impactedLines": summary["impactedLines"],
        "ordersAtRisk": summary["ordersAtRisk"],
        "valueAtRisk": summary["valueAtRisk"],
        "currency": currencies[0] if len(currencies) == 1 else (currencies[0] if currencies else "USD"),
    }

    h_code, h_resp = project(PREFIX + "humidity", "", request)
    humidity_summary = None
    if h_code == 200:
        h_data = h_resp["data"]
        zones = h_data["zones"]
        alert_zones = [z["zoneId"] for z in zones if z["status"] == "alert"]
        watch_zones = [z["zoneId"] for z in zones if z["status"] == "watch"]
        lots_at_risk = sum(z["lotsAtRisk"] for z in zones)
        open_issues = sum(len(z["openIssueUids"]) for z in zones)
        humidity_summary = {
            "asOf": h_data["asOf"],
            "status": "alert" if alert_zones else ("watch" if watch_zones else "ok"),
            "alertZones": alert_zones,
            "watchZones": watch_zones,
            "lotsAtRisk": lots_at_risk,
            "openIssues": open_issues,
            "synthetic": True,
        }

    supplier_summary = None
    if supplier_report_fn is not None:
        rep = supplier_report_fn()
        s_rows = [r for r in rep.get("rows", []) if r.get("eligible")]
        if s_rows:
            on_time = sum(r["onTime"] for r in s_rows)
            delivered = sum(r["eligible"] for r in s_rows)
            worst = min(s_rows, key=lambda r: (r["preciseRatioPct"], r["supplierId"]))
            supplier_summary = {
                "onTimeCount": on_time,
                "deliveredCount": delivered,
                "onTimePct": round(100.0 * on_time / delivered, 2) if delivered else None,
                "supplierCount": len(s_rows),
                "worstSupplier": {
                    "uid": worst["supplierId"],
                    "name": worst["supplierName"],
                    "onTime": worst["onTime"],
                    "delivered": worst["eligible"],
                    "onTimePct": round(worst["preciseRatioPct"], 2),
                },
            }

    priorities = []
    if humidity_summary and humidity_summary["alertZones"]:
        priorities.append({
            "severity": "high",
            "category": "humidity",
            "title": "Humidity alert in " + ", ".join(humidity_summary["alertZones"]),
            "detail": f'{humidity_summary["lotsAtRisk"]} lots at risk · {humidity_summary["openIssues"]} open SCO issues',
            "targetView": "warehouse-intelligence",
            "operation": "humidity",
        })
    if inbound["lateLines"] > 0:
        top_action = max(actions_list, key=lambda a: (a["valueAtRisk"], a["ordersAtRisk"], a["id"]))
        priorities.append({
            "severity": "high",
            "category": "inbound",
            "title": f'Late inbound: {inbound["lateLines"]} lines ({inbound["ordersAtRisk"]} orders at risk)',
            "detail": f'Top exposure: {top_action["supplierId"]} · {top_action["partId"]} ({top_action["ordersAtRisk"]} orders, {top_action["valueAtRisk"]} {top_action["currency"]})',
            "targetView": "impact-explorer",
            "operation": "actions",
            "preset": {"asOf": args["asOf"], "shiftDays": "0"},
        })
    if supplier_summary and supplier_summary.get("worstSupplier"):
        ws = supplier_summary["worstSupplier"]
        priorities.append({
            "severity": "medium",
            "category": "supplier",
            "title": f'Lowest on-time supplier: {ws["name"]}',
            "detail": f'{ws["onTimePct"]}% on-time ({ws["onTime"]}/{ws["delivered"]} delivered lines)',
            "targetView": "analytics-workbench",
            "operation": "supplier-report",
            "supplierId": ws["uid"],
        })
    top_part = actions_list[0]["partId"] if actions_list else "PART004"
    priorities.append({
        "severity": "info",
        "category": "expiry",
        "title": f"Verify FEFO eligible lot for {top_part}",
        "detail": f"Check next lot clearing the 21-day cutoff from {args['asOf']}",
        "targetView": "warehouse-intelligence",
        "operation": "expiry",
        "preset": {"productId": top_part, "asOf": args["asOf"], "locationId": "LOC-WARE-001"},
    })

    data = {
        "asOf": actions_data["asOf"],
        "supplierOnTime": supplier_summary,
        "humidity": humidity_summary,
        "inbound": inbound,
        "priorities": priorities,
    }
    return 200, {"schema": "northstar.operation.v1", "operation": "brief", "mode": "native", "source": "SCO", "data": data}

def project_humidity_compare(args, request):
    out = {}
    for label in ("baseline", "target"):
        ts = args[label]
        st, raw = request("/api/hr/humidity/zones?" + urlencode({"asOf": ts}), allow_missing=True)
        if st == 404:
            return 404, {"status": "no-completed-cycle", "message": f"Humidity cycle {ts} has not been computed."}
        if st != 200:
            raise RuntimeError("native humidity cycle unavailable")
        parsed = validate_humidity(json.loads(raw), allow_historical=True)
        if parsed["asOf"] != ts:
            raise ValueError("humidity asOf mismatch")
        out[label] = parsed
    base_zones = {z["zoneId"]: z for z in out["baseline"]["zones"]}
    tgt_zones = {z["zoneId"]: z for z in out["target"]["zones"]}
    deltas = []
    for zid in ("Z-DOCK", "Z-BULK", "Z-PICK", "Z-PACK"):
        bz, tz = base_zones[zid], tgt_zones[zid]
        brh = bz.get("current", {}).get("rh")
        trh = tz.get("current", {}).get("rh")
        deltas.append({
            "zoneId": zid,
            "baselineStatus": bz["status"],
            "targetStatus": tz["status"],
            "baselineRH": brh,
            "targetRH": trh,
            "deltaRH": round(trh - brh, 1) if (brh is not None and trh is not None) else None,
            "baselineLotsAtRisk": bz["lotsAtRisk"],
            "targetLotsAtRisk": tz["lotsAtRisk"],
            "deltaLotsAtRisk": tz["lotsAtRisk"] - bz["lotsAtRisk"],
            "openIssueUids": tz.get("openIssueUids", []),
        })
    summary = {
        "baselineLotsAtRisk": sum(d["baselineLotsAtRisk"] for d in deltas),
        "targetLotsAtRisk": sum(d["targetLotsAtRisk"] for d in deltas),
        "deltaLotsAtRisk": sum(d["deltaLotsAtRisk"] for d in deltas),
        "baselineAlertZones": [d["zoneId"] for d in deltas if d["baselineStatus"] == "alert"],
        "targetAlertZones": [d["zoneId"] for d in deltas if d["targetStatus"] == "alert"],
        "targetOpenIssues": sum(len(d["openIssueUids"]) for d in deltas),
    }
    return 200, {
        "schema": "northstar.operation.v1",
        "operation": "humidity-compare",
        "mode": "native",
        "source": "SCO",
        "data": {
            "synthetic": True,
            "locationId": out["target"]["locationId"],
            "generatorVersion": out["target"]["generatorVersion"],
            "baselineAsOf": out["baseline"]["asOf"],
            "targetAsOf": out["target"]["asOf"],
            "summary": summary,
            "deltas": deltas,
        },
    }

def project(path, query, request, product_lookup=None, supplier_report_fn=None):
    op, route, identity, args = target(path, query)
    if op == "catalog":
        return project_catalog(request)
    if op == "brief":
        return project_brief(args, request, supplier_report_fn=supplier_report_fn)
    if op == "humidity-compare":
        return project_humidity_compare(args, request)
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

# Cache only the verified version and read-only catalog, never operational metrics.
_version_lock = threading.Lock()
_version_key = None
_version_until = 0.0
_catalog_lock = threading.Lock()
_catalog_key = None
_catalog_until = 0.0
_catalog_value = None

def read_operation(path, query):
    global _version_key, _version_until, _catalog_key, _catalog_until, _catalog_value
    op, _, _, _ = target(path, query)
    from native_report import NativeAdapter
    from consumer import supplier_projection
    from reports import supplier_report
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
    def supplier_report_fn():
        return supplier_report(supplier_projection(adapter.request), "native")
    try:
        with _version_lock:
            if key != _version_key or time.monotonic() >= _version_until:
                status, raw = adapter.request("/api/SC/scdata/v1/backend-version")
                if status != 200 or raw.decode().strip() != "1.7.3":
                    raise RuntimeError("unexpected SCO version")
                _version_key, _version_until = key, time.monotonic()+300
        if op == "catalog":
            with _catalog_lock:
                if key == _catalog_key and time.monotonic() < _catalog_until and _catalog_value is not None:
                    return _catalog_value
            res = project(path, query, request, product_lookup)
            with _catalog_lock:
                _catalog_key, _catalog_until, _catalog_value = key, time.monotonic()+300, res
            return res
        return project(path, query, request, product_lookup, supplier_report_fn=supplier_report_fn)
    except Exception:
        with _version_lock:
            _version_key, _version_until = None, 0.0
        if op == "catalog":
            with _catalog_lock:
                _catalog_key, _catalog_until, _catalog_value = None, 0.0, None
        raise
