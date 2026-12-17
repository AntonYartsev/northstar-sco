import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from local_analytics import handler, API
from reports import supplier_report

class LocalTests(unittest.TestCase):
    def setUp(self):
        self.calls = 0
        self.fail = False
        def fixture():
            self.calls += 1
            if self.fail: raise RuntimeError("fixture failure")
            return supplier_report({"source":"native SCO Business KPI","asOf":None,
                "suppliers":[{"supplierId":"TEST","supplierName":"Fixture <supplier>",
                 "onTime":1,"eligible":3,"onTimePct":34,"preciseOnTimePct":33.333333}]},"native")
        self.server = HTTPServer(("127.0.0.1",0),handler(fixture))
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
    def request(self,path,method="GET",headers=None):
        c=HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            c.request(method,path,headers=headers or {})
            r=c.getresponse()
            return r.status,r.read()
        finally:c.close()
    def test_native_report_and_html_same_identity(self):
        code,body=self.request(API)
        self.assertEqual(code,200)
        report=json.loads(body)
        self.assertEqual(report["rows"][0]["eligible"],3)
        self.assertIsNone(report["asOf"])
        code,html=self.request("/supplier-report.html")
        self.assertEqual(code,200)
        self.assertIn(report["reportId"].encode(),html)
        self.assertIn(b"Fixture &lt;supplier&gt;",html)
        self.assertNotIn(b"Fixture <supplier>",html)
    def test_failure_no_fallback(self):
        self.fail=True
        status,body=self.request(API)
        self.assertEqual(status,503)
        self.assertNotIn(b"rows",body)
        self.assertEqual(self.request("/supplier-report.html")[0],503)
    def test_static_and_scope(self):
        self.assertEqual(self.request("/")[0],200)
        self.assertIn(b"supplier-report-panel",self.request("/")[1])
        self.assertEqual(self.request("/supplier-report.js")[0],200)
        self.assertEqual(self.request("/../analytics/native_report.py")[0],404)
        self.assertEqual(self.request(API,headers={"Host":"example.com"})[0],400)
        self.assertEqual(self.request(API,headers={"Sec-Fetch-Site":"cross-site"})[0],403)
        self.assertEqual(self.request(API,"POST")[0],405)
        self.assertEqual(self.calls,0)
if __name__=="__main__":unittest.main()
