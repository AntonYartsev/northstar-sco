"""Bounded failure and zero-denominator contract tests; no live E1 mutation."""
import json
import unittest
from http.server import HTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen
from local_analytics import handler, API
from reports import supplier_report

def row(uid, on_time, eligible, pct):
    return dict(supplierId=uid, supplierName="Test Supplier", onTime=on_time,
                eligible=eligible, onTimePct=pct, preciseOnTimePct=pct,
                source="native SCO Business KPI")

class PowerBIResilience(unittest.TestCase):
    def test_zero_denominator_is_null_not_zero_percent(self):
        doc=supplier_report({"source":"native SCO Business KPI","suppliers":[row("SUP-Z",0,0,None)]},"native")
        self.assertIsNone(doc["rows"][0]["preciseRatioPct"])
        self.assertEqual(doc["rows"][0]["eligible"],0)
        self.assertEqual(doc["classification"],"Native SCO Business KPI; live source")

    def test_missing_count_rejected(self):
        with self.assertRaises(ValueError):
            supplier_report({"source":"native SCO Business KPI","suppliers":[row("SUP-M",None,1,None)]},"native")

    def test_invalid_denominator_rejected(self):
        with self.assertRaises(ValueError):
            supplier_report({"source":"native SCO Business KPI","suppliers":[row("SUP-I",2,1,100)]},"native")

    def test_unavailable_then_recovery_no_fallback(self):
        state={"available":False}
        def provider():
            if not state["available"]:
                raise RuntimeError("simulated upstream outage")
            return supplier_report({"source":"native SCO Business KPI",
                "suppliers":[row("SUP-R",1,2,50.0)]},"native")
        server=HTTPServer(("127.0.0.1",0),handler(provider=provider))
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        url="http://127.0.0.1:%d%s"%(server.server_port,API)
        try:
            with self.assertRaises(HTTPError) as caught:
                urlopen(url,timeout=3)
            self.assertEqual(caught.exception.code,503)
            self.assertNotIn("SUP-R",caught.exception.read().decode())
            caught.exception.close()
            state["available"]=True
            with urlopen(url,timeout=3) as response:
                doc=json.load(response)
                self.assertEqual(response.status,200)
            self.assertEqual(doc["rows"][0]["eligible"],2)
            self.assertEqual(doc["rows"][0]["preciseRatioPct"],50.0)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

if __name__=="__main__":
    unittest.main()
