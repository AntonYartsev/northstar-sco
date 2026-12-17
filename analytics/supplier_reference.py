"""Independent pinned-CSV oracle, not a live KPI or substitute for native SCO."""
import csv
import datetime as dt
import json
import hashlib
import io
import sys
from pathlib import Path
from collections import defaultdict
from decimal import Decimal, ROUND_CEILING

def reference(folder, as_of="2026-12-11"):
    manifest=json.loads((Path(__file__).resolve().parents[1]/"research/sco-capability-census/dataset-manifest.json").read_text(encoding="utf-8"))
    entries={Path(x["path"]).name:x for x in manifest["files"]}
    def read(name):
        filename=name+".csv"
        entry=entries[filename]
        raw=(folder/filename).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=entry["sha256"]:
            raise ValueError("pinned source digest mismatch: "+filename)
        reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
        rows=list(reader)
        if reader.fieldnames!=entry["columns"] or len(rows)!=entry["rows"]:
            raise ValueError("pinned source contract mismatch: "+filename)
        return rows
    suppliers={r["ID"]:r["Name"] for r in read("suppliers")}
    assert len(suppliers)==len(set(suppliers.values())), "Supplier names ambiguous"
    orders={r["ID"]:r for r in read("purchaseOrders")}
    shipments={r["ID"]:r for r in read("supplyShipments")}
    lines=read("supplyShipmentLines")
    order_lines={r["ID"]:r for r in read("purchaseOrderLines")}
    linked=defaultdict(set)
    for line in lines:
        shipment=shipments[line["ShipmentId"]]
        order=orders[line["OrderId"]]
        ol=order_lines[line["OrderLineId"]]
        assert ol["OrderId"]==order["ID"] and ol["ProductId"]==line["ProductId"]
        assert shipment["SupplierId"]==order["SupplierId"]
        linked[shipment["ID"]].add(order["ID"])
    counts={uid:{"supplierId":uid,"supplierName":name,"onTime":0,"eligible":0,"excluded":0,"toleranceDifferences":0} for uid,name in suppliers.items()}
    for uid,shipment in shipments.items():
        row=counts[shipment["SupplierId"]]
        a,c=shipment["DeliveryDate"],shipment["CommittedDeliveryDate"]
        if shipment["Status"]!="Delivered" or not a or not c or a[:10]>as_of:
            row["excluded"]+=1
            continue
        assert uid in linked,"Delivered shipment has no purchase order link"
        delay=dt.datetime.fromisoformat(a)-dt.datetime.fromisoformat(c)
        on_time=delay<=dt.timedelta(hours=8)
        row["eligible"]+=1
        row["onTime"]+=int(on_time)
        row["toleranceDifferences"]+=int(on_time!=(delay<=dt.timedelta(0)))
    for row in counts.values():
        row["onTimePct"]=round(100*row["onTime"]/row["eligible"],6) if row["eligible"] else None
    return {"source":"pinned CSV reference only","asOf":as_of,"shipments":len(shipments),"linkedShipmentLines":len(lines),"suppliers":list(counts.values())}

def project_native(response, suppliers):
    """Project native percentage/count values; join labels to unique stable supplier IDs."""
    by_name={s["supplierName"]:s["supplierId"] for s in suppliers}
    if len(by_name)!=len(suppliers): raise ValueError("ambiguous supplier labels")
    if response.get("kpiName")!="HRSupplierOnTime" or response.get("expandDimension")!="supplier":
        raise ValueError("unexpected native KPI identity or dimension")
    values={}
    for value in response.get("values",[]):
        uid=by_name.get(value["label"])
        if uid is None or uid in values: raise ValueError("unknown or duplicate supplier")
        raw=value.get("details",{}).get("rawValue")
        base=value.get("details",{}).get("baseValue")
        pct=value.get("value")
        if base is None or raw is None: raise ValueError("missing native denominator")
        if not 0<=raw<=base: raise ValueError("invalid native counts")
        exact=Decimal(100)*Decimal(raw)/Decimal(base) if base else None
        if base:
            if pct is None: raise ValueError("missing native percentage")
            reported=Decimal(str(pct))
            if abs(reported-exact)>Decimal("0.05") and reported!=exact.to_integral_value(rounding=ROUND_CEILING):
                raise ValueError("inconsistent native percentage")
        values[uid]={"supplierId":uid,"onTime":raw,"eligible":base,"onTimePct":pct if base else None,"preciseOnTimePct":round(float(exact),6) if base else None,"source":"native SCO Business KPI"}
    return [values.get(s["supplierId"],{"supplierId":s["supplierId"],"onTime":None,"eligible":None,"onTimePct":None,"preciseOnTimePct":None,"source":"unavailable"}) for s in suppliers]

if __name__=="__main__":
    print(json.dumps(reference(Path(sys.argv[1])),indent=2))
