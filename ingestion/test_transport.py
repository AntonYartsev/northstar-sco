import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from portable import map_row, reconcile_batch
from live import NativeAdapter

class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send_json(self,code,obj):
        raw=json.dumps(obj).encode()
        self.send_response(code);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        self.server.accepts.append((self.path,self.headers.get("Accept")))
        if self.path.endswith("/backend-version"):
            if self.headers.get("Accept")=="application/json":
                self.send_response(406);self.send_header("Content-Length","0");self.end_headers();return
            self.send_response(200);self.send_header("Content-Length","5");self.end_headers();self.wfile.write(b"1.7.3");return
        if self.path.endswith("carriers?pageSize=1"): self.send_json(200,list(self.server.rows.values())[:1]);return
        if self.path.endswith("/carriers/C1"):
            row=self.server.rows.get("C1")
            self.send_json(200,row) if row else self.send_json(404,{});return
        self.send_json(404,{})
    def do_POST(self):
        self.server.accepts.append((self.path,self.headers.get("Accept")))
        obj=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith("/action/query"):
            self.server.sql_calls+=1
            if obj["query"].startswith("SELECT COUNT(*)"):
                self.send_json(200,{"result":{"content":[{"RowCount":len(self.server.rows)}]}});return
            assert obj["query"].startswith("SELECT ") and obj["parameters"]==["C1"]
            row=self.server.rows.get("C1")
            self.send_json(200,{"result":{"content":[row] if row else []}});return
        if self.path.endswith("/carriers"):
            self.server.posts+=1
            self.server.rows[obj["uid"]]=obj
            self.send_json(201,obj);return
        self.send_json(404,{})

class TransportTest(unittest.TestCase):
    def test_preflight_then_safe_resume(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),FixtureHandler)
        server.rows={};server.posts=0;server.sql_calls=0;server.accepts=[]
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            record=map_row("carriers",{"ID":"C1","Name":"UPS","Type":"Common","Status":"Active"})
            a=NativeAdapter("http://127.0.0.1:"+str(server.server_port),"SC","fixture","fixture",[record])
            a.preflight(["carriers"])
            with tempfile.TemporaryDirectory() as tmp:
                receipt=Path(tmp)/"r.json"
                def run(write):
                    return reconcile_batch([record],a,receipt,source_id="fixture",target_id=a.identity,allow_write=write)
                self.assertEqual(run(False)["items"]["carriers/C1"]["status"],"ABSENT")
                self.assertEqual(server.posts,0)
                self.assertEqual(run(True)["items"]["carriers/C1"]["status"],"CREATED")
                self.assertEqual(run(True)["items"]["carriers/C1"]["status"],"MATCHED")
                self.assertEqual(server.posts,1)
                self.assertGreaterEqual(server.sql_calls,3)
        finally:
            server.shutdown();server.server_close();t.join(timeout=2)

    def test_backend_version_accept_header(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),FixtureHandler)
        server.rows={};server.posts=0;server.sql_calls=0;server.accepts=[]
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        try:
            record=map_row("carriers",{"ID":"C1","Name":"UPS","Type":"Common","Status":"Active"})
            a=NativeAdapter("http://127.0.0.1:"+str(server.server_port),"SC","fixture","fixture",[record])
            a.preflight(["carriers"])
            a.get("carriers","C1")
            a.post("carriers",record["body"])
            version_accepts=[hdr for path,hdr in server.accepts if path.endswith("/backend-version")]
            other_accepts=[hdr for path,hdr in server.accepts if not path.endswith("/backend-version")]
            self.assertEqual(version_accepts,["*/*"])
            self.assertTrue(other_accepts)
            self.assertEqual(set(other_accepts),{"application/json"})
        finally:
            server.shutdown();server.server_close();t.join(timeout=2)

if __name__=="__main__": unittest.main()
