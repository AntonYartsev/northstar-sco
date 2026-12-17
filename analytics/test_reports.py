import csv,io,json,unittest
from reports import supplier_report,csv_bytes,json_bytes,jsonl_bytes,render_html

def fixture():
    return {"source":"native SCO Business KPI","asOf":None,"suppliers":[
        {"supplierId":"SUP-1","supplierName":"=SUM(1,2)","onTime":1,"eligible":3,"onTimePct":34,"preciseOnTimePct":33.333333,"source":"native SCO Business KPI"},
        {"supplierId":"SUP-2","supplierName":"<script>alert(1)</script>","onTime":None,"eligible":None,"onTimePct":None,"preciseOnTimePct":None,"source":"unavailable"},
        {"supplierId":"SUP-3","supplierName":"Cr\u00e8me","onTime":0,"eligible":2,"onTimePct":0,"preciseOnTimePct":0,"source":"native SCO Business KPI"}]}
class Reports(unittest.TestCase):
    def doc(self):return supplier_report(fixture(),"native","2026-12-07T00:00:00+00:00")
    def test_roundtrip(self):
        d=self.doc();self.assertEqual(json.loads(json_bytes(d)),d)
        items=[json.loads(l) for l in jsonl_bytes(d).splitlines()]
        self.assertEqual(items[0]["reportId"],d["reportId"])
        self.assertEqual([{k:v for k,v in r.items() if k not in ("kind","reportId")} for r in items[1:]],d["rows"])
    def test_csv(self):
        rows=list(csv.DictReader(io.StringIO(csv_bytes(self.doc()).decode("utf-8-sig"))))
        self.assertEqual(rows[0]["supplierName"],"'=SUM(1,2)")
        self.assertEqual(rows[1]["eligible"],"");self.assertEqual(rows[2]["onTime"],"0")
        self.assertEqual(rows[2]["supplierName"],"Cr\u00e8me")
        self.assertEqual(len({x["reportId"] for x in rows}),1)
    def test_escaped_html(self):
        h=render_html(self.doc());self.assertNotIn("<script>",h);self.assertIn("&lt;script&gt;",h);self.assertIn("Unavailable",h)
    def test_stable_identity(self):
        a=self.doc();b=supplier_report(fixture(),"native","2026-12-08T00:00:00+00:00");self.assertEqual(a["reportId"],b["reportId"])
    def test_source_guard(self):
        with self.assertRaises(ValueError):supplier_report(fixture(),"reference")
    def test_duplicate(self):
        r=fixture();r["suppliers"].append(r["suppliers"][0])
        with self.assertRaises(ValueError):supplier_report(r,"native")
    def test_malformed_counts(self):
        for n in (-1,.5,True,float("nan"),4):
            with self.subTest(n=n):
                r=fixture();r["suppliers"][0]["onTime"]=n
                with self.assertRaises(ValueError):supplier_report(r,"native")
    def test_inconsistent_ratio(self):
        r=fixture();r["suppliers"][0]["preciseOnTimePct"]=99
        with self.assertRaises(ValueError):supplier_report(r,"native")
    def test_null_denominator(self):
        r=fixture();r["suppliers"][1]["onTimePct"]=0
        with self.assertRaises(ValueError):supplier_report(r,"native")
if __name__=="__main__":unittest.main()
