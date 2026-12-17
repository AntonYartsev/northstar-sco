"""Operator-run, read-only live consumer checks. No imports, installs, or humidity computation.

Run only on the approved populated SCO instance. Credentials supplied locally.
Records counts and outcomes, not credentials or raw customer/issue data.
"""
import argparse,csv,getpass,io,json,os,sys,threading,time
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlencode
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_analytics import LocalHTTPServer,handler,API
from operations import PREFIX

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--origin",required=True)
    p.add_argument("--prompt-credentials",action="store_true")
    args=p.parse_args()
    os.environ["HR_SCO_ORIGIN"]=args.origin
    if args.prompt_credentials:
        if not sys.stdin.isatty() or not sys.stderr.isatty():p.error("interactive terminal required")
        os.environ["HR_SCO_USER"]=input("SCO user: ").strip()
        os.environ["HR_SCO_PASSWORD"]=getpass.getpass("SCO password (hidden): ")
    if not all(os.environ.get(k) for k in ("HR_SCO_USER","HR_SCO_PASSWORD")):p.error("configure credentials locally")
    results=[]
    with LocalHTTPServer(("127.0.0.1",0),handler()) as srv:
        th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
        def fetch(path):
            c=HTTPConnection("127.0.0.1",srv.server_port,timeout=40)
            try:
                c.request("GET",path);r=c.getresponse();return r.status,r.read()
            finally:c.close()
        def op(name,params):
            code,raw=fetch(PREFIX+name+"?"+urlencode(params));body=json.loads(raw)
            if code==200:
                assert body["schema"]=="northstar.operation.v1" and body["operation"]==name and body["mode"]=="native"
                return body["data"]
            if name=="humidity" and code==404 and body.get("status")=="no-completed-cycle":raise LookupError("no completed cycle")
            raise AssertionError("unexpected HTTP "+str(code))
        def check(name,fn):
            t=time.monotonic()
            try:
                v=fn();state="PASS"
            except LookupError:v="No completed cycle; read-only check cannot create one";state="BLOCKED"
            except (AssertionError,ValueError,RuntimeError,KeyError,OSError,TypeError):v="Contract or transport failed; inspect locally";state="FAIL"
            results.append({"check":name,"status":state,"detail":v,"elapsedMs":round((time.monotonic()-t)*1000)})
        def expiry(product,location=None):
            q={"productId":product}
            if location:q["locationId"]=location
            b=op("expiry",q);assert b["productId"]==product and b.get("productName"),"missing product name"
            return {"product":product,"nameResolved":True,"quantity":b["lot"]["quantity"]}
        def missing():
            code,raw=fetch(PREFIX+"expiry?"+urlencode({"productId":"PART004","locationId":"HR-NO-SUCH-LOCATION"}))
            assert code==404 and json.loads(raw)["status"]=="no-eligible-lot"
            return "typed no eligible lot"
        def actions(shift):
            b=op("actions",{"shiftDays":shift});assert b["summary"]["lateLines"]==45
            return {"lateLines":45,"ordersAtRisk":b["summary"]["ordersAtRisk"]}
        def scenario(supplier=None,shift=3):
            q={"shiftDays":shift}
            if supplier:q["supplierId"]=supplier
            b=op("scenario",q)
            if supplier=="SUP-0004" and shift==3:
                assert b["delta"]["missedWeekBaskets"]==594 and abs(b["delta"]["missedWeekValue"]-33484.06)<.005
            if not supplier:assert len(b["suppliers"])==6
            return {"supplier":supplier,"shift":shift,"resultValidated":True}
        def humidity():
            b=op("humidity",{});return {"cycle":b["asOf"],"synthetic":b["synthetic"],"zones":[{"zoneId":z["zoneId"],"status":z["status"],"lotsAtRisk":z["lotsAtRisk"]} for z in b["zones"]]}
        def report():
            code,raw=fetch(API);assert code==200
            b=json.loads(raw);assert b["mode"]=="native" and len(b["rows"])==6
            n=sum(r["onTime"] for r in b["rows"]);den=sum(r["eligible"] for r in b["rows"]);assert (n,den)==(994,1667)
            code,raw=fetch(API+".csv");assert code==200
            rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
            assert len(rows)==6 and all(r["reportId"]==b["reportId"] for r in rows)
            return {"supplierGroups":6,"onTime":n,"eligible":den,"reportId":b["reportId"]}
        try:
            check("expiry PART004 warehouse",lambda:expiry("PART004","LOC-WARE-001"))
            check("expiry PART001",lambda:expiry("PART001"))
            check("expiry typed missing",missing)
            check("actions +0",lambda:actions(0));check("actions +5",lambda:actions(5))
            check("scenario ranking",scenario)
            check("scenario SUP-0004 +3",lambda:scenario("SUP-0004",3))
            check("scenario SUP-0001 +14",lambda:scenario("SUP-0001",14))
            check("current humidity cycle",humidity)
            check("native supplier JSON/CSV parity",report)
        finally:srv.shutdown();th.join(timeout=3)
    print(json.dumps({"scope":"live consumer reads only","results":results},indent=2))
    return 0 if all(r["status"]=="PASS" for r in results) else 1
if __name__=="__main__":raise SystemExit(main())
