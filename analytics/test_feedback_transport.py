"""Read-only transport and bounded version cache controls."""
import json, os, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
import operations
from native_report import NativeAdapter

class MissingHandler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        data = b"x"*65537 if self.path == "/large" else b'{"error":"no eligible lot"}'
        self.send_response(404)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

class Transport(unittest.TestCase):
    def test_404_opt_in_and_bound(self):
        with HTTPServer(("127.0.0.1",0),MissingHandler) as s:
            th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
            try:
                a=NativeAdapter(f"http://127.0.0.1:{s.server_port}","SC","fixture","fixture",[])
                self.assertEqual(a.request("/missing",allow_missing=True),(404,b""))
                self.assertEqual(a.request("/missing",allow_missing=True,missing_body=True),(404,b'{"error":"no eligible lot"}'))
                with self.assertRaises(RuntimeError): a.request("/large",allow_missing=True,missing_body=True)
            finally: s.shutdown();th.join(timeout=2)

class VersionCache(unittest.TestCase):
    def test_version_cache_and_failure_invalidation(self):
        calls=[]
        fail=[False]
        class Fake:
            def __init__(self,origin,*args):self.origin=origin
            def request(self,route,**kwargs):
                calls.append(route)
                if route.endswith("/backend-version"):return 200,b"1.7.3"
                if fail[0]:raise RuntimeError("failed")
                return 200,json.dumps({"asOf":"2026-12-11 00:00:00","shiftDays":0,"summary":{"lateLines":0,"impactedLines":0,"ordersAtRisk":0,"valueAtRisk":0},"actions":[]}).encode()
        with patch.dict(os.environ,{"HR_SCO_ORIGIN":"http://127.0.0.1:1234","HR_SCO_USER":"fixture","HR_SCO_PASSWORD":"fixture"}),patch("native_report.NativeAdapter",Fake),patch.object(operations,"_version_key",None),patch.object(operations,"_version_until",0):
            def read():return operations.read_operation(operations.PREFIX+"actions","")
            self.assertEqual(read()[0],200);self.assertEqual(read()[0],200)
            self.assertEqual(sum(x.endswith("/backend-version") for x in calls),1)
            fail[0]=True
            with self.assertRaises(RuntimeError):read()
            fail[0]=False;self.assertEqual(read()[0],200)
            self.assertEqual(sum(x.endswith("/backend-version") for x in calls),2)
            with patch.object(operations,"_version_until",0):
                self.assertEqual(read()[0],200)
            self.assertEqual(sum(x.endswith("/backend-version") for x in calls),3)
            with patch.dict(os.environ,{"HR_SCO_ORIGIN":"http://127.0.0.1:1235"}):
                self.assertEqual(read()[0],200)
            self.assertEqual(sum(x.endswith("/backend-version") for x in calls),4)
if __name__=="__main__":unittest.main()
