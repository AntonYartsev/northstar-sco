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

if __name__=="__main__": unittest.main()
