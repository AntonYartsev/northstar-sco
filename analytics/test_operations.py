import json
import unittest
from operations import PREFIX, BadQuery, target, project

ASOF = "2026-12-11 00:00:00"
LOT = {"productId":"PART004", "asOf":ASOF, "cutoff":"2027-01-01 00:00:00", "lot":{"lotId":"lot-1", "siteLocationId":"LOC-WARE-001", "expirationDate":"2027-01-01 11:05:00", "quantity":70, "quantityUom":"Each"}}
DELTA = {"missedWeekBaskets":594,"missedWeekValue":33484.06,"shortBaskets":-1,"shortValue":-2.0}

class Tests(unittest.TestCase):
    def check(self, op, query, body, status=200):
        called=[]
        def request(route, allow_missing=False):
            called.append((route,allow_missing))
            return status,json.dumps(body).encode()
        result=project(PREFIX+op,query,request)
        self.assertEqual(len(called),1)
        self.assertTrue(called[0][1])
        return called[0][0],result
    def test_expiry(self):
        route,(code,body)=self.check("expiry","productId=PART004&locationId=LOC-WARE-001",LOT)
        self.assertEqual(route,"/api/hr/expiry/next-lot/PART004?locationId=LOC-WARE-001&asOf=2026-12-11")
        self.assertEqual((code,body["data"]),(200,LOT))
    def test_missing_is_not_zero(self):
        _,(code,body)=self.check("expiry","productId=PART004",{},404)
        self.assertEqual(code,404);self.assertNotIn("data",body)
    def test_reject_wrong_lot(self):
        with self.assertRaises(ValueError):self.check("expiry","productId=PART005",LOT)
        with self.assertRaises(ValueError):self.check("expiry","productId=PART004&locationId=NOPE",LOT)
        with self.assertRaises(ValueError):self.check("expiry","productId=PART004",{**LOT,"lot":{**LOT["lot"],"expirationDate":"2026-12-31 23:59:59"}})
    def test_actions_empty_is_valid(self):
        data={"asOf":ASOF,"shiftDays":0,"summary":{"lateLines":0,"impactedLines":0,"ordersAtRisk":0,"valueAtRisk":0},"actions":[]}
        _,(code,body)=self.check("actions","",data)
        self.assertEqual((code,body["data"]["summary"]["lateLines"]),(200,0))
    def test_actions_summary_mismatch(self):
        data={"asOf":ASOF,"shiftDays":0,"summary":{"lateLines":1,"impactedLines":0,"ordersAtRisk":0,"valueAtRisk":0},"actions":[]}
        with self.assertRaises(ValueError):self.check("actions","",data)
    def test_scenario_ranking(self):
        data={"asOf":ASOF,"shiftDays":3,"suppliers":[{"supplierId":"SUP-0004","delta":DELTA,"firmOrdersAtRisk":0}]}
        _,(code,body)=self.check("scenario","shiftDays=3",data)
        self.assertEqual((code,body["data"]),(200,data))
    def test_scenario_detail(self):
        data={"asOf":ASOF,"shiftDays":3,"supplierId":"SUP-0004","delta":DELTA,"firmOrdersAtRisk":0,"weeks":[{"basketId":"PROD003","weekStart":"2026-12-14","extraShort":594,"extraValue":33484.06}]}
        _,(code,body)=self.check("scenario","supplierId=SUP-0004",data)
        self.assertEqual((code,body["data"]),(200,data))
    def test_no_humidity_or_write_route(self):
        for op in ("run","../actions","semantic"):
            with self.subTest(op=op),self.assertRaises(BadQuery):target(PREFIX+op,"")
    def test_humidity_current_only(self):
        fixture = {"synthetic":True,"generatorVersion":"fixture","locationId":"LOC-WARE-001","asOf":"2026-12-11T06:00:00Z","zones":[{"zoneId":z,"status":"ok","lotsAlert":0,"lotsWatch":0,"lotsOk":0,"lotsAtRisk":0,"openIssueUids":[],"forecast48h":{"readings":0,"maxRH":None,"minMarginC":None}} for z in ("Z-DOCK","Z-BULK","Z-PICK","Z-PACK")]}
        route,(code,body)=self.check("humidity","",fixture)
        self.assertEqual((route,code,body["data"]),("/api/hr/humidity/zones",200,fixture))
        with self.assertRaises(BadQuery): target(PREFIX+"humidity","asOf=2026-12-11")
        fixture["zones"][0]["lotsAlert"]=1
        with self.assertRaises(ValueError): self.check("humidity","",fixture)
    def test_typed_no_lot(self):
        missing={k:LOT[k] for k in ("productId","asOf","cutoff")}
        missing["error"]="no eligible lot"
        _,(code,body)=self.check("expiry","productId=PART004",missing,404)
        self.assertEqual((code,body["status"]),(404,"no-eligible-lot"))
        missing["productId"]="PART005"
        _,(_,body)=self.check("expiry","productId=PART004",missing,404)
        self.assertEqual(body["status"],"not-found")
    def test_no_completed_cycle(self):
        for message in ("no weather data", "no completed cycle; run POST /run first",
                        "no completed cycle for asOf 2026-12-11T06:00:00Z; run POST /run first"):
            with self.subTest(message=message):
                route,(code,body)=self.check("humidity","",{"error":message},404)
                self.assertEqual((route,code,body["status"]),("/api/hr/humidity/zones",404,"no-completed-cycle"))
                self.assertNotIn("data",body)
        for missing in ({}, {"error":"not found"}, {"error":"no completed cycle; run POST /run first (unrelated)"}):
            with self.subTest(missing=missing):
                _,(code,body)=self.check("humidity","",missing,404)
                self.assertEqual((code,body["status"]),(404,"not-found"))
        with self.assertRaises(RuntimeError):
            self.check("humidity","",{"error":"no completed cycle; run POST /run first"},503)
    def test_product_name(self):
        code,body=project(PREFIX+"expiry","productId=PART004",lambda *a,**kw:(200,json.dumps(LOT).encode()),lambda uid:"Fixture name")
        self.assertEqual(body["data"]["productName"],"Fixture name")
    def test_bad_query(self):
        for op,q in (("expiry","productId=../../etc"),("expiry",""),("expiry","productId=PART004&productId=PART005"),("actions","shiftDays=31"),("actions","asOf=2026-02-31"),("scenario","url=http://other"),("actions","supplierId=SUP-0004")):
            with self.subTest(op=op,q=q),self.assertRaises(BadQuery):target(PREFIX+op,q)
    def test_bad_clock_shift_and_numbers(self):
        data={"asOf":ASOF,"shiftDays":7,"suppliers":[{"supplierId":"SUP-0004","delta":DELTA,"firmOrdersAtRisk":0}]}
        with self.assertRaises(ValueError):self.check("scenario","shiftDays=3",data)
        data["shiftDays"]=3;data["suppliers"][0]["delta"]={**DELTA,"missedWeekBaskets":-1}
        with self.assertRaises(ValueError):self.check("scenario","shiftDays=3",data)
    def test_catalog_projection_and_validation(self):
        with self.assertRaises(BadQuery):
            target(PREFIX+"catalog","pageSize=10")
        routes=[]
        def request(route, allow_missing=False):
            routes.append(route)
            if "products" in route:
                return 200, json.dumps([{"uid":"PART004","name":"Dark Chocolate"},{"uid":"BAD/UID","name":"Skip"},{"uid":"PART001","name":"Butter"}]).encode()
            if "suppliers" in route:
                return 200, json.dumps({"items":[{"uid":"SUP-0002","name":"Golden Oven"},{"uid":"SUP-0001","name":"Cocoa Ridge"}]}).encode()
            return 200, json.dumps({"data":[{"uid":"LOC-WARE-001","name":"Main Warehouse"}]}).encode()
        code, body = project(PREFIX+"catalog", "", request)
        self.assertEqual(code, 200)
        self.assertEqual(body["operation"], "catalog")
        self.assertEqual([x["uid"] for x in body["data"]["products"]], ["PART001", "PART004"])
        self.assertEqual([x["uid"] for x in body["data"]["suppliers"]], ["SUP-0001", "SUP-0002"])
        self.assertEqual(body["data"]["locations"], [{"uid":"LOC-WARE-001","name":"Main Warehouse"}])
        self.assertEqual(len(routes), 3)
    def test_brief_projection_full_and_no_humidity_cycle(self):
        with self.assertRaises(BadQuery):
            target(PREFIX+"brief","shiftDays=3")
        actions_doc={
            "asOf":ASOF,"shiftDays":0,
            "summary":{"lateLines":1,"impactedLines":1,"ordersAtRisk":3,"valueAtRisk":1250.5},
            "actions":[{"id":"ACT-1","supplierId":"SUP-0002","partId":"PART004","purchaseOrderId":"PO-1","committedDate":"2026-12-10","expectedDate":"2026-12-13","currency":"USD","ordersAtRisk":3,"basketsAtRisk":10,"valueAtRisk":1250.5,"impacted":[{"salesOrderId":"SO-1","salesOrderLineId":"SOL-1"}]}],
        }
        humidity_doc={
            "synthetic":True,"generatorVersion":"v1","locationId":"LOC-WARE-001","asOf":"2026-12-11T12:00:00Z",
            "zones":[
                {"zoneId":"Z-DOCK","status":"alert","lotsAlert":2,"lotsWatch":0,"lotsOk":0,"lotsAtRisk":2,"openIssueUids":["ISS-1","ISS-2"],"forecast48h":{"readings":1,"maxRH":95.0,"minMarginC":0.5}},
                {"zoneId":"Z-BULK","status":"ok","lotsAlert":0,"lotsWatch":0,"lotsOk":5,"lotsAtRisk":0,"openIssueUids":[],"forecast48h":{"readings":0,"maxRH":None,"minMarginC":None}},
                {"zoneId":"Z-PICK","status":"ok","lotsAlert":0,"lotsWatch":0,"lotsOk":5,"lotsAtRisk":0,"openIssueUids":[],"forecast48h":{"readings":0,"maxRH":None,"minMarginC":None}},
                {"zoneId":"Z-PACK","status":"ok","lotsAlert":0,"lotsWatch":0,"lotsOk":5,"lotsAtRisk":0,"openIssueUids":[],"forecast48h":{"readings":0,"maxRH":None,"minMarginC":None}},
            ],
        }
        sup_rep={"rows":[
            {"supplierId":"SUP-0001","supplierName":"Cocoa Ridge","onTime":60,"eligible":100,"preciseRatioPct":60.0},
            {"supplierId":"SUP-0002","supplierName":"Golden Oven","onTime":40,"eligible":100,"preciseRatioPct":40.0},
        ]}
        def request_full(route, allow_missing=False):
            if route.startswith("/api/hr/v1/actions"):
                return 200, json.dumps(actions_doc).encode()
            if route == "/api/hr/humidity/zones":
                return 200, json.dumps(humidity_doc).encode()
            return 404, b"{}"
        code, body = project(PREFIX+"brief", "", request_full, supplier_report_fn=lambda: sup_rep)
        self.assertEqual(code, 200)
        d = body["data"]
        self.assertEqual(d["supplierOnTime"]["onTimePct"], 50.0)
        self.assertEqual(d["supplierOnTime"]["worstSupplier"]["uid"], "SUP-0002")
        self.assertEqual(d["humidity"]["alertZones"], ["Z-DOCK"])
        self.assertEqual(d["humidity"]["openIssues"], 2)
        self.assertEqual(d["inbound"]["lateLines"], 1)
        self.assertEqual([p["category"] for p in d["priorities"]], ["humidity", "inbound", "supplier", "expiry"])

        def request_no_cycle(route, allow_missing=False):
            if route.startswith("/api/hr/v1/actions"):
                return 200, json.dumps(actions_doc).encode()
            if route == "/api/hr/humidity/zones":
                return 404, json.dumps({"error":"no completed cycle; run POST /run first"}).encode()
            return 404, b"{}"
        code2, body2 = project(PREFIX+"brief", "", request_no_cycle, supplier_report_fn=lambda: sup_rep)
        self.assertEqual(code2, 200)
        self.assertIsNone(body2["data"]["humidity"])
        self.assertEqual([p["category"] for p in body2["data"]["priorities"]], ["inbound", "supplier", "expiry"])
    def test_humidity_compare_deltas_and_validation(self):
        with self.assertRaises(BadQuery):
            target(PREFIX+"humidity-compare", "baseline=2026-12-11")
        with self.assertRaises(BadQuery):
            target(PREFIX+"humidity-compare", "extra=1")
        calm = {
            "synthetic":True,"generatorVersion":"v1","locationId":"LOC-WARE-001","asOf":"2026-12-11T06:00:00Z","current":False,
            "zones":[
                {"zoneId":z,"status":"ok","lotsAlert":0,"lotsWatch":0,"lotsOk":24,"lotsAtRisk":0,
                 "current":{"validAt":"2026-12-11T06:00:00Z","tempC":12,"dewPointC":2,"marginC":10,"rh":45.0},
                 "forecast48h":{"readings":1,"maxRH":50.0,"minMarginC":8.0}}
                for z in ("Z-DOCK","Z-BULK","Z-PICK","Z-PACK")
            ],
        }
        storm = {
            "synthetic":True,"generatorVersion":"v1","locationId":"LOC-WARE-001","asOf":"2026-12-11T12:00:00Z","current":True,
            "zones":[
                {"zoneId":"Z-DOCK","status":"alert","lotsAlert":24,"lotsWatch":0,"lotsOk":0,"lotsAtRisk":24,
                 "openIssueUids":[f"ISS-D-{i}" for i in range(24)],
                 "current":{"validAt":"2026-12-11T12:00:00Z","tempC":12,"dewPointC":11.8,"marginC":0.2,"rh":98.7},
                 "forecast48h":{"readings":1,"maxRH":98.7,"minMarginC":0.2}},
                {"zoneId":"Z-BULK","status":"alert","lotsAlert":14,"lotsWatch":0,"lotsOk":0,"lotsAtRisk":14,
                 "openIssueUids":[f"ISS-B-{i}" for i in range(14)],
                 "current":{"validAt":"2026-12-11T12:00:00Z","tempC":15,"dewPointC":14.0,"marginC":1.0,"rh":54.8},
                 "forecast48h":{"readings":1,"maxRH":54.8,"minMarginC":1.0}},
                {"zoneId":"Z-PICK","status":"ok","lotsAlert":0,"lotsWatch":0,"lotsOk":10,"lotsAtRisk":0,"openIssueUids":[],
                 "current":{"validAt":"2026-12-11T12:00:00Z","tempC":18,"dewPointC":8.0,"marginC":10.0,"rh":46.0},
                 "forecast48h":{"readings":1,"maxRH":46.0,"minMarginC":10.0}},
                {"zoneId":"Z-PACK","status":"ok","lotsAlert":0,"lotsWatch":0,"lotsOk":10,"lotsAtRisk":0,"openIssueUids":[],
                 "current":{"validAt":"2026-12-11T12:00:00Z","tempC":18,"dewPointC":8.0,"marginC":10.0,"rh":46.0},
                 "forecast48h":{"readings":1,"maxRH":46.0,"minMarginC":10.0}},
            ],
        }
        def req(route, allow_missing=False):
            if "2026-12-11T06%3A00%3A00Z" in route: return 200, json.dumps(calm).encode()
            if "2026-12-11T12%3A00%3A00Z" in route: return 200, json.dumps(storm).encode()
            return 404, b'{"error":"no completed cycle"}'
        code, body = project(PREFIX+"humidity-compare", "", req)
        self.assertEqual(code, 200)
        d = body["data"]
        self.assertEqual(d["summary"]["baselineLotsAtRisk"], 0)
        self.assertEqual(d["summary"]["targetLotsAtRisk"], 38)
        self.assertEqual(d["summary"]["deltaLotsAtRisk"], 38)
        self.assertEqual(d["summary"]["targetAlertZones"], ["Z-DOCK", "Z-BULK"])
        self.assertEqual(d["summary"]["targetOpenIssues"], 38)
        self.assertEqual(d["deltas"][0]["deltaRH"], 53.7)
        code404, body404 = project(PREFIX+"humidity-compare", "baseline=2026-12-10T06:00:00Z", req)
        self.assertEqual((code404, body404["status"]), (404, "no-completed-cycle"))

if __name__=="__main__": unittest.main()
