"""Versioned, read-only report exports. No live calls or credentials."""
import csv, hashlib, html, io, json, math
from datetime import datetime, timezone
from pathlib import Path

SCHEMA="northstar.report.v1"
MODES={
    "native":"Native SCO Business KPI; live source",
    "reference":"Pinned source reference; not live SCO",
    "qualification":"Recorded isolated native qualification; not live SCO"
}
FIELDS=("supplierId","supplierName","onTime","eligible","nativeReportedPct","preciseRatioPct","rowSource")
LABELS=("Supplier UID","Supplier","On time","Eligible","Native reported (%)","Precise ratio (%)","Source")
def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
def count(v):
    if v is None:return None
    if type(v) not in (int,float) or not math.isfinite(v) or int(v)!=v or v<0:raise ValueError("invalid count")
    return int(v)
def pct(v):
    if v is None:return None
    if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100:raise ValueError("invalid percentage")
    return v
def supplier_report(report,mode,generated_at=None):
    if mode not in MODES:raise ValueError("unknown mode")
    expected={"native":"native SCO Business KPI","reference":"pinned CSV reference only","qualification":"Recorded isolated native qualification cube"}[mode]
    if report["source"]!=expected:raise ValueError("mode/source mismatch")
    rows=[];seen=set()
    for r in report["suppliers"]:
        uid=r["supplierId"];name=r["supplierName"]
        if not isinstance(uid,str) or not uid.strip() or uid in seen or not isinstance(name,str) or not name.strip():raise ValueError("invalid supplier identity")
        seen.add(uid)
        n,d=count(r["onTime"]),count(r["eligible"])
        if (n is None)!=(d is None) or (d is not None and n>d):raise ValueError("inconsistent counts")
        native=pct(r["onTimePct"]) if mode!="reference" else None
        precise=pct(r["onTimePct"] if mode=="reference" else r.get("preciseOnTimePct"))
        if not d:
            if precise is not None or native is not None:raise ValueError("percentage without denominator")
        elif precise is None or abs(precise-100*n/d)>0.000001:
            raise ValueError("inconsistent precise ratio")
        if mode!="reference" and d and (native is None or (abs(native-100*n/d)>0.05 and native!=math.ceil(100*n/d))):
            raise ValueError("inconsistent native ratio")
        rows.append(dict(zip(FIELDS,(uid,name,n,d,native,precise,r.get("source",expected)))))
    if not rows:raise ValueError("no report rows")
    payload={"schema":SCHEMA,"reportType":"supplier-performance","mode":mode,"classification":MODES[mode],"source":expected,"asOf":report.get("asOf"),"columns":list(FIELDS),"rows":rows}
    # Stable ID deliberately excludes export time; only report data and provenance.
    payload["reportId"]=hashlib.sha256(canonical(payload)).hexdigest()
    payload["generatedAt"]=generated_at or datetime.now(timezone.utc).isoformat()
    return payload
def safe_cell(v):
    if v is None:return ""
    if not isinstance(v,str):return v
    # Spreadsheet formula injection guard, including leading whitespace/control characters.
    return "'"+v if v.lstrip().startswith(("=","+","-","@")) or v.startswith(("\t","\r","\n")) else v
def csv_bytes(doc):
    fields=("schema","reportId","mode","classification","asOf","generatedAt")+FIELDS
    out=io.StringIO(newline="")
    w=csv.DictWriter(out,fieldnames=fields,lineterminator="\r\n")
    w.writeheader()
    for row in doc["rows"]:
        w.writerow({k:safe_cell((row if k in FIELDS else doc).get(k)) for k in fields})
    return out.getvalue().encode("utf-8-sig")
def json_bytes(doc):
    return json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False).encode("utf-8")+b"\n"
def jsonl_bytes(doc):
    meta={k:v for k,v in doc.items() if k!="rows"}
    return b"\n".join([canonical({"kind":"report",**meta})]+[canonical({"kind":"row","reportId":doc["reportId"],**r}) for r in doc["rows"]])+b"\n"
def render_html(doc):
    def esc(v):return html.escape("Unavailable" if v is None else str(v))
    def cell(v,k):
        if v is not None and k.endswith("Pct"):return esc(f"{v:.6f}".rstrip("0").rstrip(".")+"%")
        return esc(v)
    headers="".join("<th>"+esc(x)+"</th>" for x in LABELS)
    body="".join("<tr>"+"".join("<td>"+cell(r[k],k)+"</td>" for k in FIELDS)+"</tr>" for r in doc["rows"])
    return """<!doctype html><html lang="en"><meta charset="utf-8"><title>Northstar | Supplier performance</title>
<style>@page{size:A4 landscape;margin:15mm}*{box-sizing:border-box}body{font:12px/1.5 Arial,sans-serif;color:#132638;margin:0}h1{font-size:24px;margin:6px 0}header{border-bottom:3px solid #14877d;padding-bottom:10px;margin-bottom:18px}.eyebrow{letter-spacing:1.8px;color:#14877d;font-weight:bold}table{width:100%;border-collapse:collapse;table-layout:fixed}th,td{text-align:left;padding:9px 6px;border-bottom:1px solid #cdd9e3;overflow-wrap:anywhere}th{background:#e4eef3;font-size:11px}tr{break-inside:avoid}thead{display:table-header-group}th:nth-child(2){width:21%}th:nth-child(7){width:21%}.meta{font-size:10px;color:#415366;overflow-wrap:anywhere}.note{background:#eef4f8;padding:10px;margin-top:16px}footer{margin-top:12px;color:#415366;font-size:10px}</style>
<header><div class="eyebrow">NORTHSTAR / OPERATIONS REPORT</div><h1>Supplier performance</h1><strong>"""+esc(doc["classification"])+"""</strong><div class="meta">Source: """+esc(doc["source"])+""" | As of: """+esc(doc["asOf"])+""" | Generated: """+esc(doc["generatedAt"])+"""</div></header>
<table><thead><tr>"""+headers+"""</tr></thead><tbody>"""+body+"""</tbody></table><p class="note">Native reported percentage is retained separately from the precise numerator / denominator ratio. Unavailable values are not zero. This report does not authorize operational action.</p><footer>Schema: """+esc(doc["schema"])+""" | Report ID: """+esc(doc["reportId"])+"""</footer></html>"""
def pdf_bytes(doc):
    # Reuse browser installed for the existing Streamlit qualification.
    # No remote URL, JavaScript, network access or shell interpolation.
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge",headless=True)
        try:
            ctx=browser.new_context(java_script_enabled=False)
            ctx.route("**/*",lambda route:route.abort())
            page=ctx.new_page()
            page.set_content(render_html(doc),wait_until="load",timeout=10000)
            result=page.pdf(format="A4",landscape=True,print_background=True,prefer_css_page_size=True)
            if not result.startswith(b"%PDF-") or b"%%EOF" not in result[-64:]:raise RuntimeError("invalid PDF output")
            return result
        finally:browser.close()
