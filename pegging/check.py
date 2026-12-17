"""Compare HR.PeggingAPI (/api/hr/v1/actions and /scenario) with independent calcs over the CrunchCo CSVs.
Usage: python3 pegging/check.py <path to CrunchCo dataset dir>
Env: SCO_BASE_URL or SCO_URL (default http://localhost:52773), SCO_AUTH user:pass or SCO_USER/SCO_PASS (default superuser/SYS)."""
import base64, bisect, csv, json, os, sys, urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta

BASE = (os.environ.get("SCO_BASE_URL") or os.environ.get("SCO_URL", "http://localhost:52773")).rstrip("/") + "/api/hr/v1/actions"
AUTH = "Basic " + base64.b64encode((os.environ.get("SCO_AUTH") or f"{os.environ.get('SCO_USER','superuser')}:{os.environ.get('SCO_PASS','SYS')}").encode()).decode()
if len(sys.argv) != 2:
    sys.exit(__doc__)
D = sys.argv[1]
DEFAULT = "2026-12-11 00:00:00"
TIMEOUT = float(os.environ.get("SCO_TIMEOUT", "120"))  # seconds per request

def rows(name):
    return list(csv.DictReader(open(os.path.join(D, name + ".csv"), newline="")))

def call(params=None, auth=True, path="actions"):
    url = BASE.rsplit("/", 1)[0] + "/" + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Authorization": AUTH} if auth else {})
    # transport failure or non-JSON body -> a status string that equals no expected code, and the reason in the body
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r: st, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        st, raw = e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        return "connection failed", {"_error": f"{url}: {e}"}
    try:
        return st, json.loads(raw)
    except ValueError:
        return f"{st} non-JSON", {"_error": f"{url}: {raw[:200]!r}"}

# ---- independent model (CSV status/header names differ from SQL) ----
orders = {r["ID"]: r for r in rows("salesOrders") if r["Status"].lower() in ("open", "partialship")}
shipped = defaultdict(float)
for r in rows("salesShipmentLines"): shipped[r["OrderLineId"]] += float(r["Quantity"])
bom = defaultdict(lambda: defaultdict(float))
for r in rows("BOM"):
    if r["Is Alternate"].upper() == "NO": bom[r["ProductId"]][r["ItemId"]] += float(r["Quantity"])
inv = [r for r in rows("productInventory") if float(r["Quantity"]) > 0]
sup_ship = {r["ID"]: r for r in rows("supplyShipments")}
sup_lines = rows("supplyShipmentLines")
po = {r["ID"]: r for r in rows("purchaseOrders")}
po_lines = rows("purchaseOrderLines")

so_lines = {}  # line id -> info (remaining > 0 only)
for r in rows("salesOrderLines"):
    o = orders.get(r["OrderId"])
    rem = float(r["Quantity"]) - shipped[r["ID"]]
    if o and rem > 0:
        so_lines[r["ID"]] = dict(id=r["ID"], so=o["ID"], cust=o["CustomerId"], loc=o["ShipTo"], basket=r["ProductId"], qty=rem,
                                 need=o["RequestShipDate"][:10], value=float(r["Value"]), cur=r["Currency"])

def expected(as_of, shift):
    cutoff = (datetime.fromisoformat(as_of) + timedelta(days=21)).isoformat(" ")
    onhand = defaultdict(float)
    for r in inv:
        if r["ExpirationDate"] >= cutoff: onhand[r["ProductId"]] += float(r["Quantity"])
    inbound, late = [], []  # (part, qty, committed, expected)
    for r in sup_lines:
        s = sup_ship[r["ShipmentId"]]
        if s["Status"].lower() != "shipped": continue
        is_late = s["ETA"] > s["CommittedDeliveryDate"]
        exp = (datetime.fromisoformat(s["ETA"][:10]) + timedelta(days=shift if is_late else 0)).strftime("%Y-%m-%d")
        t = (r["ProductId"], float(r["Quantity"]), s["CommittedDeliveryDate"][:10], exp)
        inbound.append(t)
        if is_late: late.append((r["ID"], t))
    on_ship = defaultdict(float)
    for r in sup_lines: on_ship[r["OrderLineId"]] += float(r["Quantity"])
    for r in po_lines:
        p = po[r["OrderId"]]
        rest = float(r["Quantity"]) - on_ship[r["ID"]]
        if p["Status"].lower() in ("open", "partialship") and rest > 0:
            d = p["RequestedDeliveryDate"][:10]
            inbound.append((r["ProductId"], rest, d, d))
    # demand per part
    need_by_part = defaultdict(list)
    for L in so_lines.values():
        for part, q in bom[L["basket"]].items():
            need_by_part[part].append((L["need"], L["so"], L["id"], L["qty"] * q))
    def run(col):
        short = defaultdict(set)
        for part, dem in need_by_part.items():
            ev = sorted((t[col], t[1]) for t in inbound if t[0] == part)
            dates = [e[0] for e in ev]
            cum = [0.0]
            for e in ev: cum.append(cum[-1] + e[1])
            used = 0.0
            for need, so, lid, req in sorted(dem):
                have = onhand[part] + cum[bisect.bisect_right(dates, need)] - used
                if have >= req: used += req
                else: short[lid].add(part)
        return short
    s_com, s_exp = run(2), run(3)
    acts = {}
    for sid, (part, qty, com, exp) in late:
        acts["late-inbound:" + sid] = {lid for lid in s_exp if lid not in s_com and part in s_exp[lid] and com <= so_lines[lid]["need"] < exp}
    return acts

def compare(label, as_of, shift, params):
    st, body = call(params)
    if st != 200:
        return check(f"{label}: HTTP 200", (st, body), 200)
    want = expected(as_of, shift)
    got = {a["id"]: {i["salesOrderLineId"] for i in a["impacted"]} for a in body["actions"]}
    check(f"{label}: action ids ({len(want)})", set(got), set(want))
    check(f"{label}: impacted SO lines per action", got, want)
    union = set().union(*want.values()) if want else set()
    exp_sum = {"impactedLines": len(union), "ordersAtRisk": len({so_lines[l]["so"] for l in union}),
               "valueAtRisk": round(sum(so_lines[l]["value"] for l in union), 2)}
    s = body["summary"]
    check(f"{label}: summary", {k: s[k] for k in exp_sum}, exp_sum)
    per = {a["id"]: round(sum(so_lines[l]["value"] for l in want.get(a["id"], ())), 2) for a in body["actions"]}
    check(f"{label}: per-action valueAtRisk", {a["id"]: a["valueAtRisk"] for a in body["actions"]}, per)
    vals = [(-a["valueAtRisk"], a["id"]) for a in body["actions"]]
    check(f"{label}: sorted by valueAtRisk desc, id", vals, sorted(vals))
    print("INFO", label, s)

fails = 0
def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print("PASS" if ok else "FAIL", name, "" if ok else f"got {got} want {want}")

compare("shiftDays=0", DEFAULT, 0, {"shiftDays": 0})
compare("shiftDays=3", DEFAULT, 3, {"shiftDays": 3})
compare("default params", DEFAULT, 0, None)
compare("asOf=2026-12-30 shiftDays=30", "2026-12-30 00:00:00", 30, {"asOf": "2026-12-30", "shiftDays": 30})

# ---- scenario endpoint: independent model ----
import math
SUPPLIERS = [r["ID"] for r in rows("suppliers")]
PLAN = rows("demandPlan")
_acc = defaultdict(list)
for r in rows("salesOrderLines"):
    if float(r["Quantity"]) > 0: _acc[r["ProductId"]].append(float(r["Value"]) / float(r["Quantity"]))
PRICE = {p: sum(v) / len(v) for p, v in _acc.items()}

def scenario_model(as_of, sup, n):
    """-> (short per bucket id, bucket list, firm SO ids short in scenario)."""
    T = datetime.fromisoformat(as_of)
    cutoff = (T + timedelta(days=21)).isoformat(" ")
    onhand = defaultdict(float)
    for r in inv:
        if r["ExpirationDate"] >= cutoff: onhand[r["ProductId"]] += float(r["Quantity"])
    sent = defaultdict(float)
    for r in sup_lines: sent[r["OrderLineId"]] += float(r["Quantity"])
    items = []  # [part, qty, supplier, date]
    for r in sup_lines:
        s = sup_ship[r["ShipmentId"]]
        if s["Status"].lower() == "shipped": items.append([r["ProductId"], float(r["Quantity"]), s["SupplierId"], s["ETA"][:10]])
    for r in po_lines:
        p = po[r["OrderId"]]
        rest = float(r["Quantity"]) - sent[r["ID"]]
        if p["Status"].lower() in ("open", "partialship") and rest > 0:
            items.append([r["ProductId"], rest, p["SupplierId"], p["RequestedDeliveryDate"][:10]])
    def shifted(it):
        d = datetime.fromisoformat(it[3]) + timedelta(days=n if it[2] == sup else 0)
        return d.strftime("%Y-%m-%d")
    base_dates = [it[3] for it in items]
    scn_dates = [shifted(it) for it in items]
    # firm demand rows (need, so, line, part, qty)
    firm = [(L["need"], L["so"], L["id"], part, L["qty"] * q) for L in so_lines.values() for part, q in bom[L["basket"]].items()]
    def firm_short(dates):
        out = set()
        for part in {f[3] for f in firm}:
            alloc = 0.0
            for need, so, lid, _, req in sorted(f for f in firm if f[3] == part):
                have = onhand[part] + sum(it[1] for it, d in zip(items, dates) if it[0] == part and d <= need) - alloc
                if have >= req: alloc += req
                else: out.add((lid, so))
        return out
    # buckets
    buckets = []
    for r in PLAN:
        st = datetime.fromisoformat(r["StartDate"])
        if st + timedelta(days=int(r["PeriodLength"])) <= T: continue
        lo, hi = r["StartDate"][:10], (st + timedelta(days=int(r["PeriodLength"]))).strftime("%Y-%m-%d")
        rem = float(r["Quantity"]) - sum(L["qty"] for L in so_lines.values() if L["basket"] == r["Product"] and lo <= L["need"] < hi)
        if rem > 0: buckets.append((lo, r["ID"], r["Product"], rem))
    buckets.sort()
    def forecast(dates):
        used = defaultdict(float)
        short = {}
        for lo, bid, prod, rem in buckets:
            cov = rem
            for part, bq in bom[prod].items():
                evs = [(d, it[1]) for it, d in zip(items, dates) if it[0] == part] + [(f[0], -f[4]) for f in firm if f[3] == part]
                bal = lambda t: onhand[part] + sum(x for d, x in evs if d <= t)
                prot = min(bal(t) for t in {d for d, _ in evs} | {lo} if t >= lo)
                cov = min(cov, math.floor((prot - used[part]) / bq))
            cov = max(0, min(rem, cov))
            for part, bq in bom[prod].items(): used[part] += cov * bq
            short[bid] = rem - cov
        return short
    sb, ss = forecast(base_dates), forecast(scn_dates)
    # firm order at risk = line short in the scenario run but not in the base run (same rule as /actions step 5)
    short_base = firm_short(base_dates)
    risk = {so for lid, so in firm_short(scn_dates) if (lid, so) not in short_base}
    parts = sorted({it[0] for it in items if it[2] == sup})
    price_of = {bid: PRICE.get(prod, 0.0) for lo, bid, prod, rem in buckets}
    return sb, ss, buckets, risk, parts, price_of

def scenario_expected(as_of, sup, n):
    sb, ss, buckets, risk, parts, price_of = scenario_model(as_of, sup, n)
    d_n = sum(ss.values()) - sum(sb.values())
    d_v = sum(ss[b] * price_of[b] for b in ss) - sum(sb[b] * price_of[b] for b in sb)
    rows_ = {(b[1], ss[b[1]] - sb[b[1]]) for b in buckets if ss[b[1]] - sb[b[1]] > 0}
    mw_n = sum(e for _, e in rows_)
    mw_v = sum((ss[b[1]] - sb[b[1]]) * price_of[b[1]] for b in buckets if ss[b[1]] - sb[b[1]] > 0)
    return dict(n=d_n, v=d_v, risk=len(risk), rows=rows_, parts=parts, base_n=sum(sb.values()), mw_n=mw_n, mw_v=mw_v)

def scn_call(params):
    return call(params, path="scenario")

for n in (3, 7):
    for sup in SUPPLIERS:
        label = f"scenario {sup} +{n}d"
        st, body = scn_call({"supplierId": sup, "shiftDays": n})
        if st != 200:
            check(label + ": HTTP 200", (st, body), 200); continue
        w = scenario_expected(DEFAULT, sup, n)
        check(label + ": delta shortBaskets", body["delta"]["shortBaskets"], w["n"])
        check(label + ": delta shortValue", abs(body["delta"]["shortValue"] - w["v"]) < 0.02, True)
        check(label + ": weeks (bucketId, extraShort)", {(x["bucketId"], x["extraShort"]) for x in body["weeks"]}, w["rows"])
        check(label + ": missedWeekBaskets", body["delta"]["missedWeekBaskets"], w["mw_n"])
        check(label + ": missedWeekValue", abs(body["delta"]["missedWeekValue"] - w["mw_v"]) < 0.02, True)
        check(label + ": firmOrdersAtRisk", body["firmOrdersAtRisk"], w["risk"])
        check(label + ": partsAffected", body["partsAffected"], w["parts"])
        check(label + ": base shortBaskets", body["base"]["shortBaskets"], w["base_n"])
        print("INFO", label, body["delta"], "firmOrdersAtRisk", body["firmOrdersAtRisk"])
st, body = scn_call({"shiftDays": 3})
check("scenario summary: HTTP 200", st, 200)
want_list = [(sup, scenario_expected(DEFAULT, sup, 3)) for sup in SUPPLIERS]
got = {x["supplierId"]: x for x in body.get("suppliers", [])}
check("scenario summary: supplier ids", set(got), set(SUPPLIERS))
check("scenario summary: deltas and firmOrdersAtRisk",
      {s: (got[s]["delta"]["shortBaskets"], round(got[s]["delta"]["shortValue"]), got[s]["firmOrdersAtRisk"]) for s in got if s in SUPPLIERS},
      {s: (w["n"], round(w["v"]), w["risk"]) for s, w in want_list})
vals = [x["delta"]["missedWeekValue"] for x in body.get("suppliers", [])]
check("scenario summary: sorted by delta.missedWeekValue desc", vals, sorted(vals, reverse=True))
# status AND payload, so an unrelated 404/400 (wrong URL, gateway page) cannot pass
check("scenario unknown supplier -> 404", scn_call({"supplierId": "SUP-NOPE"}), (404, {"error": "unknown supplier", "supplierId": "SUP-NOPE"}))
check("scenario shiftDays=31 -> 400", scn_call({"shiftDays": 31}), (400, {"error": "shiftDays must be an integer 0..30", "shiftDays": "31"}))
check("scenario bad asOf -> 400", scn_call({"asOf": "bad"}), (400, {"error": "asOf must be YYYY-MM-DD or YYYY-MM-DD HH:MM:SS", "asOf": "bad"}))
check("scenario no auth -> 401", str(call(auth=False, path="scenario")[0]).split()[0], "401")

n_late = sum(1 for r in sup_lines if sup_ship[r["ShipmentId"]]["Status"].lower() == "shipped"
             and sup_ship[r["ShipmentId"]]["ETA"] > sup_ship[r["ShipmentId"]]["CommittedDeliveryDate"])
check("lateLines == late SHIPPED shipment lines", call({"shiftDays": 3})[1].get("summary", {}).get("lateLines"), n_late)
check("bad asOf -> 400", call({"asOf": "bad"}), (400, {"error": "asOf must be YYYY-MM-DD or YYYY-MM-DD HH:MM:SS", "asOf": "bad"}))
check("shiftDays=abc -> 400", call({"shiftDays": "abc"}), (400, {"error": "shiftDays must be an integer 0..30", "shiftDays": "abc"}))
check("shiftDays=31 -> 400", call({"shiftDays": 31}), (400, {"error": "shiftDays must be an integer 0..30", "shiftDays": "31"}))
check("no auth -> 401", str(call(auth=False)[0]).split()[0], "401")
print(f"FAILED {fails}" if fails else "ALL PASS")
sys.exit(1 if fails else 0)
