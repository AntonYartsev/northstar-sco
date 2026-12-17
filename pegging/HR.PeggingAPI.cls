/// Pegging / action queue prototype: late inbound supply -> sales orders at risk.
/// Read-only over SC_Data.*; netting logic runs in Embedded Python (Compute).
Class HR.PeggingAPI Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

/// Contest "today" (Dec 11, 2026); override with ?asOf=
Parameter DEFAULTASOF = "2026-12-11 00:00:00";

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/actions" Method="GET" Call="Actions"/>
<Route Url="/scenario" Method="GET" Call="Scenario"/>
</Routes>
}

ClassMethod Actions() As %Status
{
	set asOf = $get(%request.Data("asOf",1), ..#DEFAULTASOF)
	if $length(asOf)=10 set asOf = asOf_" 00:00:00"
	set h = $zdatetimeh(asOf, 3, 1, , , , , , , "")
	if h="" quit ..Reply(400, {"error":"asOf must be YYYY-MM-DD or YYYY-MM-DD HH:MM:SS", "asOf":(asOf)}.%ToJSON())
	set shift = $get(%request.Data("shiftDays",1), 0)
	if shift'?1.N!(shift>30) quit ..Reply(400, {"error":"shiftDays must be an integer 0..30", "shiftDays":(shift)}.%ToJSON())
	try {
		set sc = ..Reply(200, ..Compute($zdatetime(h,3), +shift))
	} catch ex {
		set sc = ..Fail(ex)
	}
	quit sc
}

/// Supplier-delay scenario: forecast coverage lost if supplier inbound slips by shiftDays (default 3).
ClassMethod Scenario() As %Status
{
	set asOf = $get(%request.Data("asOf",1), ..#DEFAULTASOF)
	if $length(asOf)=10 set asOf = asOf_" 00:00:00"
	set h = $zdatetimeh(asOf, 3, 1, , , , , , , "")
	if h="" quit ..Reply(400, {"error":"asOf must be YYYY-MM-DD or YYYY-MM-DD HH:MM:SS", "asOf":(asOf)}.%ToJSON())
	set shift = $get(%request.Data("shiftDays",1), 3)
	if shift'?1.N!(shift>30) quit ..Reply(400, {"error":"shiftDays must be an integer 0..30", "shiftDays":(shift)}.%ToJSON())
	set sup = $get(%request.Data("supplierId",1))
	if sup'="" {
		set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.Supplier WHERE uid = ?", sup)
		if 'rs.%Next() quit ..Reply(404, {"error":"unknown supplier", "supplierId":(sup)}.%ToJSON())
		set sup = rs.uid
	}
	try {
		set sc = ..Reply(200, ..ScenarioJson($zdatetime(h,3), +shift, sup))
	} catch ex {
		set sc = ..Fail(ex)
	}
	quit sc
}

/// Logs ex to the application error log; the client gets only a generic 500 or "unmodelled basket: <id>".
ClassMethod Fail(ex As %Exception.AbstractException) As %Status
{
	do ex.Log()
	set id = $piece(ex.DisplayString(), "unmodelled basket: ", 2)
	if id?1.(1AN,1"-",1"_",1".") quit ..Reply(500, {"error":("unmodelled basket: "_id)}.%ToJSON())
	quit ..Reply(500, {"error":"internal error, see server log"}.%ToJSON())
}

ClassMethod Reply(status As %Integer, body As %String) As %Status
{
	set %response.Status = $case(status, 200:"200 OK", 400:"400 Bad Request", 404:"404 Not Found", :"500 Internal Server Error")
	write body
	quit $$$OK
}

/// Loads demand, on hand and inbound (steps 1-3) into a Python dict. Late shipment lines get +shiftDays on expected.
ClassMethod Model(asOf As %String, shiftDays As %Integer) As %SYS.Python [ Language = python ]
{
    import iris, math
    from datetime import datetime, timedelta

    shift = int(shiftDays)
    cutoff = (datetime.strptime(asOf, "%Y-%m-%d %H:%M:%S") + timedelta(days=21)).strftime("%Y-%m-%d %H:%M:%S")

    def q(sql, *args):
        return [list(r) for r in iris.sql.exec(sql, *args)]

    def day(v):
        return str(v)[:10]

    def add_days(d, n):
        return (datetime.strptime(d, "%Y-%m-%d") + timedelta(days=n)).strftime("%Y-%m-%d")

    # 1. demand
    # note: no GROUP BY on id columns - IRIS returns the collated (upper-cased) value for grouped strings
    shipped = {}
    for uid, qty in q("SELECT salesOrderLineId, quantityShipped FROM SC_Data.SalesShipmentLine"):
        shipped[uid] = shipped.get(uid, 0.0) + float(qty)
    bom = {}
    # a basket without a valid BOM would net to zero shortage, so fail loudly instead.
    # check each raw row: summing duplicates first could hide a bad row (+2 and -1 -> +1)
    for p, item, qty in q("SELECT productId, itemId, quantity FROM SC_Data.BOM WHERE isAlternate = 0"):
        x = float(qty) if qty is not None and str(qty) != "" else float("nan")
        if not math.isfinite(x) or x <= 0:
            raise ValueError("unmodelled basket: " + str(p))
        bom.setdefault(p, {})
        bom[p][item] = bom[p].get(item, 0.0) + x
    lines = {}
    for uid, so, prod, qty, val, cur, cust, loc, need in q(
            "SELECT l.uid, l.salesOrderId, l.productId, l.quantity, l.value, l.valueCurrency, o.customerId, o.shipToLocationId, o.requestedShipDate"
            " FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid = l.salesOrderId"
            " WHERE UPPER(o.orderStatus) IN ('OPEN','PARTIALSHIP')"):
        rem = float(qty) - shipped.get(uid, 0.0)
        if rem <= 0:
            continue
        if prod not in bom:
            raise ValueError("unmodelled basket: " + str(prod))
        lines[uid] = dict(so=so, uid=uid, basket=prod, qty=rem, value=float(val or 0), cur=cur, cust=cust, loc=loc, need=day(need))
    demand = {}  # part -> [(need, so, line, required)]
    for L in lines.values():
        for part, bq in bom.get(L["basket"], {}).items():
            demand.setdefault(part, []).append((L["need"], L["so"], L["uid"], L["qty"] * bq))

    # 2. on hand
    onhand = {}
    for p, qty in q("SELECT productId, quantity FROM SC_Data.ProductInventory WHERE quantity > 0 AND expirationDate >= ?", cutoff):
        onhand[p] = onhand.get(p, 0.0) + float(qty)

    # 3. inbound: dicts with part, qty, committed, expected (dates)
    inbound = []
    late = []
    for uid, shp, po, pol, part, qty, uom, sup, com, eta in q(
            "SELECT l.uid, l.supplyShipmentId, l.purchaseOrderId, l.purchaseOrderLineId, l.productId, l.quantityShipped, l.unitOfMeasure,"
            " s.supplierId, s.committedTimeOfArrival, s.estimatedTimeOfArrival"
            " FROM SC_Data.SupplyShipmentLine l JOIN SC_Data.SupplyShipment s ON s.uid = l.supplyShipmentId"
            " WHERE UPPER(s.status) = 'SHIPPED'"):
        is_late = str(eta)[:19] > str(com)[:19]
        exp = add_days(day(eta), shift) if is_late else day(eta)
        r = dict(id="late-inbound:" + uid, sup=sup, po=po, pol=pol, shp=shp, part=part, qty=float(qty), uom=uom, com=day(com), exp=exp)
        inbound.append(r)
        if is_late:
            late.append(r)
    onship = {}
    for pol, qty in q("SELECT purchaseOrderLineId, quantityShipped FROM SC_Data.SupplyShipmentLine"):
        onship[pol] = onship.get(pol, 0.0) + float(qty)
    for uid, po, part, qty, sup, req in q(
            "SELECT l.uid, l.purchaseOrderId, l.productId, l.quantity, o.supplierId, o.requestedDeliveryDate"
            " FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder o ON o.uid = l.purchaseOrderId"
            " WHERE UPPER(o.orderStatus) IN ('OPEN','PARTIALSHIP')"):
        rest = float(qty) - onship.get(uid, 0.0)
        if rest > 0:
            inbound.append(dict(part=part, qty=rest, sup=sup, com=day(req), exp=day(req)))

    return dict(lines=lines, demand=demand, onhand=onhand, inbound=inbound, late=late, bom=bom)
}

/// Step 4 netting over m.inbound using date key datekey. Returns {soLineUid: set(short parts)}.
ClassMethod Net(m As %SYS.Python, datekey As %String) As %SYS.Python [ Language = python ]
{
    short = {}
    by_part = {}
    for r in m["inbound"]:
        by_part.setdefault(r["part"], []).append((r[datekey], r["qty"]))
    for part, dem in m["demand"].items():
        supply = by_part.get(part, [])
        alloc = 0.0
        for need, so, uid, req in sorted(dem, key=lambda d: d[:3]):
            avail = m["onhand"].get(part, 0.0) + sum(qq for d, qq in supply if d <= need) - alloc
            if avail >= req:
                alloc += req
            else:
                short.setdefault(uid, set()).add(part)
    return short
}

/// Returns the JSON document {"asOf","shiftDays","summary","actions"} as a string.
ClassMethod Compute(asOf As %String, shiftDays As %Integer) As %String [ Language = python ]
{
    import json, iris
    from datetime import datetime

    def num(x):
        x = float(x)
        return int(x) if x == int(x) else x

    shift = int(shiftDays)
    cls = iris.cls("HR.PeggingAPI")
    m = cls.Model(asOf, shift)
    lines, late = m["lines"], m["late"]
    sh_com = cls.Net(m, "com")
    sh_exp = cls.Net(m, "exp")

    # 5. impacted lines
    impacted = {u for u in sh_exp if u not in sh_com}

    # 6. actions
    actions = []
    seen_lines, seen_orders, total = set(), set(), 0.0
    for r in late:
        imp = [lines[u] for u in impacted if r["part"] in sh_exp[u] and r["com"] <= lines[u]["need"] < r["exp"]]
        imp.sort(key=lambda L: (L["need"], L["so"], L["uid"]))
        curs = sorted({L["cur"] for L in imp})
        actions.append({
            "id": r["id"], "type": "late_inbound", "supplierId": r["sup"], "purchaseOrderId": r["po"], "poLineId": r["pol"],
            "shipmentId": r["shp"], "partId": r["part"], "quantity": num(r["qty"]), "uom": r["uom"],
            "committedDate": r["com"], "expectedDate": r["exp"],
            "delayDays": (datetime.strptime(r["exp"], "%Y-%m-%d") - datetime.strptime(r["com"], "%Y-%m-%d")).days,
            "impacted": [{"salesOrderId": L["so"], "salesOrderLineId": L["uid"], "customerId": L["cust"], "shipToLocationId": L["loc"],
                          "basketId": L["basket"], "basketQty": num(L["qty"]), "requestShipDate": L["need"],
                          "value": num(L["value"]), "currency": L["cur"]} for L in imp],
            "ordersAtRisk": len({L["so"] for L in imp}),
            "basketsAtRisk": num(sum(L["qty"] for L in imp)),
            "valueAtRisk": round(sum(L["value"] for L in imp), 2),
            "currency": curs[0] if curs else "USD"})
        for L in imp:
            if L["uid"] not in seen_lines:
                seen_lines.add(L["uid"])
                seen_orders.add(L["so"])
                total += L["value"]
    actions.sort(key=lambda a: (-a["valueAtRisk"], a["id"]))
    return json.dumps({"asOf": asOf, "shiftDays": shift,
                       "summary": {"lateLines": len(late), "impactedLines": len(seen_lines), "ordersAtRisk": len(seen_orders), "valueAtRisk": round(total, 2)},
                       "actions": actions})
}

/// Scenario JSON. Expected date = ETA (no late shift); every inbound item of the supplier slips by shiftDays.
/// Forecast = DemandPlan buckets ending after asOf, minus firm SO qty of the same basket inside the bucket.
/// Firm orders have priority: protected stock at date t = min over later events of (onHand + inbound - firm SO).
ClassMethod ScenarioJson(asOf As %String, shiftDays As %Integer, supplierId As %String) As %String [ Language = python ]
{
    import json, math, iris
    from datetime import datetime, timedelta

    def q(sql, *args):
        return [list(r) for r in iris.sql.exec(sql, *args)]

    def add_days(d, n):
        return (datetime.strptime(d, "%Y-%m-%d") + timedelta(days=n)).strftime("%Y-%m-%d")

    def num(x):
        x = float(x)
        return int(x) if x == int(x) else x

    n = int(shiftDays)
    cls = iris.cls("HR.PeggingAPI")
    m = cls.Model(asOf, 0)
    lines, inbound, bom, demand, onhand = m["lines"], m["inbound"], m["bom"], m["demand"], m["onhand"]
    T = datetime.strptime(asOf, "%Y-%m-%d %H:%M:%S")

    # prices: average of value/quantity over ALL SO lines of the basket
    acc = {}
    for prod, val, qty in q("SELECT productId, value, quantity FROM SC_Data.SalesOrderLine WHERE quantity > 0"):
        acc.setdefault(prod, []).append(float(val or 0) / float(qty))
    price = {p: sum(v) / len(v) for p, v in acc.items()}

    # forecast buckets (date, plan uid, basket, remainder)
    buckets = []
    for uid, prod, start, days, qty in q("SELECT uid, productId, startDate, timeFrameDays, quantity FROM SC_Data.DemandPlan"):
        sd, days = str(start)[:10], int(days)
        if datetime.strptime(str(start)[:19], "%Y-%m-%d %H:%M:%S") + timedelta(days=days) <= T:
            continue
        if prod not in bom:
            raise ValueError("unmodelled basket: " + str(prod))
        end = add_days(sd, days)
        rem = float(qty) - sum(L["qty"] for L in lines.values() if L["basket"] == prod and sd <= L["need"] < end)
        if rem > 0:
            buckets.append((sd, uid, prod, rem))
    buckets.sort(key=lambda b: b[:2])
    bdates = {b[0] for b in buckets}

    def forecast(key):
        """{bucket uid: short baskets} using inbound date r[key]."""
        parts = {p for b in buckets for p in bom.get(b[2], {})}
        prot = {}
        for part in parts:
            ev = [(r[key], r["qty"]) for r in inbound if r["part"] == part]
            ev += [(need, -req) for need, so, uid, req in demand.get(part, [])]
            dates = sorted({d for d, _ in ev} | bdates)
            bal, cur = [], onhand.get(part, 0.0)
            for d in dates:
                bal.append(cur + sum(qq for dd, qq in ev if dd <= d))
            lo = None
            prot[part] = {}
            for d, b in zip(reversed(dates), reversed(bal)):
                lo = b if lo is None else min(lo, b)
                prot[part][d] = lo
        used, short = {}, {}
        for sd, uid, prod, rem in buckets:
            cov = rem
            for part, bq in bom.get(prod, {}).items():
                cov = min(cov, math.floor((prot[part][sd] - used.get(part, 0.0)) / bq))
            cov = max(0, min(rem, cov))
            for part, bq in bom.get(prod, {}).items():
                used[part] = used.get(part, 0.0) + cov * bq
            short[uid] = rem - cov
        return short

    def value(short):
        return sum(short[uid] * price.get(prod, 0.0) for sd, uid, prod, rem in buckets)

    base = forecast("exp")
    base_n, base_v = sum(base.values()), value(base)
    sh_base = cls.Net(m, "exp")

    def run(sup):
        for r in inbound:
            r["scn"] = add_days(r["exp"], n) if r["sup"] == sup else r["exp"]
        scn = forecast("scn")
        sh_scn = cls.Net(m, "scn")
        risk = len({lines[u]["so"] for u in sh_scn if u not in sh_base})
        delta = {"shortBaskets": num(sum(scn.values()) - base_n), "shortValue": round(value(scn) - base_v, 2)}
        # Headline metric: baskets that fall out of their planned week (sum of per-week losses, never negative).
        ex = [(scn[uid] - base[uid], prod) for sd, uid, prod, rem in buckets if scn[uid] > base[uid]]
        delta["missedWeekBaskets"] = num(sum(e for e, _ in ex))
        delta["missedWeekValue"] = round(sum(e * price.get(prod, 0.0) for e, prod in ex), 2)
        return scn, delta, risk

    out = {"asOf": asOf}
    if supplierId:
        scn, delta, risk = run(supplierId)
        weeks = []
        for sd, uid, prod, rem in buckets:
            extra = scn[uid] - base[uid]
            if extra > 0:
                weeks.append({"bucketId": uid, "basketId": prod, "weekStart": sd, "remainder": num(rem), "shortBase": num(base[uid]),
                              "shortScenario": num(scn[uid]), "extraShort": num(extra), "extraValue": round(extra * price.get(prod, 0.0), 2)})
        weeks.sort(key=lambda w: (w["weekStart"], w["basketId"]))
        out.update({"supplierId": supplierId, "shiftDays": n,
                    "base": {"shortBaskets": num(base_n), "shortValue": round(base_v, 2)},
                    "scenario": {"shortBaskets": num(sum(scn.values())), "shortValue": round(value(scn), 2)},
                    "delta": delta, "weeks": weeks, "firmOrdersAtRisk": risk,
                    "partsAffected": sorted({r["part"] for r in inbound if r["sup"] == supplierId})})
    else:
        sups = []
        for (sid,) in q("SELECT uid FROM SC_Data.Supplier"):
            scn, delta, risk = run(sid)
            sups.append({"supplierId": sid, "delta": delta, "firmOrdersAtRisk": risk})
        sups.sort(key=lambda x: (-x["delta"]["missedWeekValue"], x["supplierId"]))
        out.update({"shiftDays": n, "suppliers": sups})
    return json.dumps(out)
}

}
