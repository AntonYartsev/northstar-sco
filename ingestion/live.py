"""Native Data API adapter with independent read-only Atelier SQL verification.

No automatic writes; credentials are supplied by the operator's environment.
No network call or credential read occurs at import time.
"""
import argparse
import base64
import datetime as dt
import json
import os
import sys
import getpass
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

from portable import CONTRACT, EVIDENCE, canonical_json, map_row, read_dataset, reconcile_batch

# Verified against installed datamodelAPI.disp UrlMap and official SCO Data API.
ROUTES={
    "locations":"locations","carriers":"carriers","products":"products",
    "customers":"customers","suppliers":"suppliers","BOM":"billofmaterials",
    "demandPlan":"demandplans","productInventory":"productinventories",
    "inventoryThresholds":"inventorythresholds","purchaseOrders":"purchaseorders",
    "salesOrders":"salesorders","purchaseOrderLines":"purchaseorderlines",
    "salesOrderLines":"salesorderlines","salesShipments":"salesshipments",
    "supplyShipments":"supplyshipments","salesShipmentLines":"salesshipmentlines",
    "supplyShipmentLines":"supplyshipmentlines",
}
assert set(ROUTES)==set(CONTRACT["order"])

def plan_batches(rows, entities, batch_size, max_rows):
    """Keep receipt identities stable when expanding a bounded run later."""
    remaining=max_rows
    for entity in entities:
        for i in range(0,len(rows[entity]),batch_size):
            batch=rows[entity][i:i+batch_size]
            if len(batch)>remaining:return
            yield entity,i,batch
            remaining-=len(batch)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class NativeAdapter:
    def __init__(self, origin, namespace, user, password, records, timeout=15):
        u=urlsplit(origin)
        if u.scheme not in ("http","https") or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ("","/"):
            raise ValueError("explicit server origin required, without credentials/path")
        if u.scheme=="http" and u.hostname not in ("127.0.0.1","localhost","::1"):
            raise ValueError("non-loopback servers require HTTPS")
        if namespace!="SC": raise ValueError("qualified namespace is SC")
        self.origin=origin.rstrip("/")
        self.namespace=namespace
        self.identity=self.origin+"/"+namespace+"/1.7.3"
        self._auth="Basic "+base64.b64encode((user+":"+password).encode()).decode()
        self.timeout=timeout
        self.opener=build_opener(NoRedirect)
        self.records={(r["entity"],r["uid"]):r for r in records}

    def request(self,path,method="GET",body=None,allow_missing=False,missing_body=False):
        req=Request(self.origin+path,data=None if body is None else canonical_json(body).encode(),method=method,headers={"Authorization":self._auth,"Content-Type":"application/json","Accept":"*/*" if path.endswith("/backend-version") else "application/json"})
        try:
            with self.opener.open(req,timeout=self.timeout) as res:
                raw=res.read(16*1024*1024+1)
                if len(raw)>16*1024*1024: raise RuntimeError("response too large")
                return res.status,raw
        except HTTPError as exc:
            code=exc.code
            try:
                if allow_missing and code==404:
                    raw=exc.read(65537) if missing_body else b""
                    if len(raw)>65536: raise RuntimeError("missing response too large")
                    return 404,raw
            finally:
                exc.close()
            raise RuntimeError("native request HTTP "+str(code)) from None

    def data_path(self,entity,uid=None):
        path="/api/SC/scdata/v1/"+ROUTES[entity]
        return path if uid is None else path+"/"+quote(uid,safe="")

    def preflight(self,entities):
        status,body=self.request("/api/SC/scdata/v1/backend-version")
        if status!=200 or body.decode().strip()!="1.7.3": raise RuntimeError("unexpected SCO version")
        for entity in entities:
            status,body=self.request(self.data_path(entity)+"?pageSize=1")
            if status!=200 or not isinstance(json.loads(body),list):
                raise RuntimeError("unqualified collection "+entity)
            table=CONTRACT["entities"][entity]["class"]
            count=self.sql("SELECT COUNT(*) AS RowCount FROM SC_Data."+table,[])
            if len(count)!=1: raise RuntimeError("independent count unavailable")

    def sql(self,query,parameters):
        status,raw=self.request("/api/atelier/v1/SC/action/query","POST",{"query":query,"parameters":parameters})
        response=json.loads(raw,parse_float=Decimal)
        if status!=200 or response.get("status",{}).get("errors") or not isinstance(response.get("result",{}).get("content"),list):
            raise RuntimeError("independent SQL response failed")
        return response["result"]["content"]

    def normalize(self,entity,uid,row):
        expected=self.records[(entity,uid)]["body"]
        by_key={k.lower():v for k,v in row.items()}
        result={}
        spec=CONTRACT["entities"][entity]
        dates={spec["map"][s] for s in spec.get("datetime",[])}
        dates.update(dst for dst,src in spec.get("derived",{}).items() if src in dates)
        for key,value in expected.items():
            if key.lower() not in by_key: continue
            actual=by_key[key.lower()]
            if actual is None: result[key]=None; continue
            if key in dates and isinstance(actual,str):
                stamp=dt.datetime.fromisoformat(actual.replace("Z","+00:00"))
                if stamp.tzinfo is not None: stamp=stamp.astimezone(dt.timezone.utc).replace(tzinfo=None)
                actual=stamp.isoformat(timespec="microseconds" if stamp.microsecond else "seconds")
            elif isinstance(value,bool) and actual in (0,1,"0","1",False,True):
                actual=bool(int(actual))
            elif type(value) is int:
                n=Decimal(str(actual))
                actual=int(n) if n==n.to_integral_value() else n
            result[key]=actual
        return result

    def get(self,entity,uid):
        status,body=self.request(self.data_path(entity,uid),allow_missing=True)
        if status==404: return None
        row=json.loads(body,parse_float=Decimal)
        if not isinstance(row,dict): raise RuntimeError("unexpected UID response")
        return self.normalize(entity,uid,row)

    def post(self,entity,body):
        status,_=self.request(self.data_path(entity),"POST",body)
        if status!=201: raise RuntimeError("unexpected POST status")

    def sql_read(self,entity,uid):
        rec=self.records[(entity,uid)]
        fields=list(rec["body"])
        table=CONTRACT["entities"][entity]["class"]
        rows=self.sql("SELECT "+",".join(fields)+" FROM SC_Data."+table+" WHERE uid=?",[uid])
        if len(rows)>1: raise RuntimeError("duplicate SQL UID")
        return self.normalize(entity,uid,rows[0]) if rows else None

def main():
    p=argparse.ArgumentParser(description="Pinned SCO loader, bounded fail-closed batches")
    p.add_argument("dataset",type=Path)
    p.add_argument("--origin",required=True)
    p.add_argument("--target-id",required=True)
    p.add_argument("--receipts",required=True,type=Path)
    p.add_argument("--entity",choices=CONTRACT["order"])
    p.add_argument("--max-rows",type=int,default=100)
    p.add_argument("--batch-size",type=int,default=25)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--prompt-credentials",action="store_true",help="prompt on the operator's local terminal, never echo the password")
    p.add_argument("--preflight-only",action="store_true",help="verify configured target, all selected routes and SQL counts without writing any records")
    args=p.parse_args()
    if not 1<=args.batch_size<=100 or not 1<=args.max_rows<=30938: p.error("bounded limits required")
    rows,_=read_dataset(args.dataset)
    entities=[args.entity] if args.entity else CONTRACT["order"]
    if args.apply and args.preflight_only: p.error("--apply conflicts with --preflight-only")
    batches=[(e,i,[map_row(e,row) for row in batch]) for e,i,batch in plan_batches(rows,entities,args.batch_size,args.max_rows)]
    records=[r for _,_,batch in batches for r in batch]
    if not records and not args.preflight_only: p.error("row budget too small for first complete batch")
    # Operator supplies credentials; never log or persist them.
    user=os.environ.get("HR_SCO_USER")
    password=os.environ.get("HR_SCO_PASSWORD")
    if args.prompt_credentials:
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            p.error("credential prompt requires an interactive local terminal")
        user=input("SCO user: ").strip()
        password=getpass.getpass("SCO password (hidden): ")
    if not user or not password: p.error("use --prompt-credentials in an interactive terminal or configure HR_SCO_USER and HR_SCO_PASSWORD securely in the execution environment")
    adapter=NativeAdapter(args.origin,"SC",user,password,records)
    if args.target_id!=adapter.identity: p.error("target identity mismatch")
    selected=entities if args.preflight_only else list(dict.fromkeys(r["entity"] for r in records))
    adapter.preflight(selected)
    print("PREFLIGHT PASS",len(selected),"collections and independent SQL counts",flush=True)
    if args.preflight_only:return
    print("Planned complete batches:",len(batches),"records:",len(records),"of",sum(len(rows[e]) for e in entities),flush=True)
    # Guard a single receipt directory against concurrent writers. A hard crash
    # leaves the lock; reconcile receipts and process state before manual removal.
    args.receipts.mkdir(parents=True,exist_ok=True)
    lock=args.receipts/".loader.lock"
    try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError: raise RuntimeError("receipt directory locked; reconcile existing loader before retry") from None
    try:
        with os.fdopen(fd,"w") as f: f.write(str(os.getpid())+"\n")
        for entity,i,batch in batches:
            receipt=reconcile_batch(batch,adapter,args.receipts/(entity+"-"+str(i)+".json"),source_id=CONTRACT["source_revision"],target_id=args.target_id,limit=args.batch_size,allow_write=args.apply)
            print(entity,i,{status:sum(v["status"]==status for v in receipt["items"].values()) for status in ("ABSENT","MATCHED","CREATED")},flush=True)
    finally:
        lock.unlink()

if __name__=="__main__":
    main()
