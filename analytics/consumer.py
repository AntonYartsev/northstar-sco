"""Read-only native supplier analytics consumer. No network calls at import."""
import json
from urllib.parse import urlencode
from supplier_reference import project_native

def supplier_projection(fetch):
    suppliers=[]
    for page in range(100):
        status,raw=fetch("/api/SC/scdata/v1/suppliers?"+urlencode({"pageSize":1000,"pageIndex":page,"sortBy":"uid"}))
        items=json.loads(raw)
        if status!=200 or not isinstance(items,list): raise RuntimeError("supplier collection unavailable")
        suppliers.extend({"supplierId":x["uid"],"supplierName":x["name"]} for x in items)
        if len(items)<1000: break
    else: raise RuntimeError("supplier pagination limit")
    if len(suppliers)!=len({s["supplierId"] for s in suppliers}): raise RuntimeError("duplicate supplier UID")
    if not suppliers: raise RuntimeError("supplier dataset unavailable")
    status,raw=fetch("/api/SC/scbi/v1/kpi/values/HRSupplierOnTime?expandDimension=supplier")
    if status!=200: raise RuntimeError("native KPI unavailable")
    data=json.loads(raw)
    rows=project_native(data,suppliers)
    names={s["supplierId"]:s["supplierName"] for s in suppliers}
    for row in rows: row["supplierName"]=names[row["supplierId"]]
    return {"source":"native SCO Business KPI","kpi":"HRSupplierOnTime","asOf":None,"qualification":"live-read; snapshot completeness not established by this consumer","suppliers":rows}
