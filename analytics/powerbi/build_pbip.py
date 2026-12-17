"""Generate a private Northstar PBIR project from the existing validated model.

Default model uses the existing live M query. Reference mode embeds a labeled
snapshot only for offline Desktop qualification. No publish or install.
"""
import argparse, json
from pathlib import Path

BASE="https://developer.microsoft.com/json-schemas/fabric/item/"
TABLE="SupplierPerformance"
PAGE="supplier_performance"
def dump(root,path,value):
    p=root/path
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def schema(path,version):
    return BASE+path+"/"+version+"/schema.json"
def field(name,kind="Column"):
    return {"field":{kind:{"Expression":{"SourceRef":{"Entity":TABLE}},"Property":name}},
            "queryRef":TABLE+"."+name,"nativeQueryRef":name,"active":True}
def literal(s):
    return {"expr":{"Literal":{"Value":"'"+s.replace("'","''")+"'"}}}
def visual(name,typ,x,y,w,h,roles,title,z):
    return {"$schema":schema("report/definition/visualContainer","2.7.0"),
            "name":name,"position":{"x":x,"y":y,"z":z,"width":w,"height":h,"tabOrder":z},
            "visual":{"visualType":typ,"query":{"queryState":{role:{"projections":fields} for role,fields in roles.items()}},
                      "visualContainerObjects":{"title":[{"properties":{"show":{"expr":{"Literal":{"Value":"true"}}},"text":literal(title)}}]}}}
def m_literal(value):
    if value is None:return "null"
    if isinstance(value,str):return '"'+value.replace('"','""')+'"'
    return str(value)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--model",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--reference",type=Path)
    a=p.parse_args()
    if a.out.exists():raise SystemExit("output already exists")
    model=json.loads(a.model.read_text(encoding="utf-8-sig"))
    tab=model["model"]["tables"][0]
    assert tab["name"]==TABLE and len(tab["partitions"])==1
    if a.reference:
        doc=json.loads(a.reference.read_text(encoding="utf-8-sig"))
        assert doc["schema"]=="northstar.report.v1" and doc["mode"]=="reference" and len(doc["rows"])==6
        cols=[c["name"] for c in tab["columns"]]
        merged=[dict(r,**{k:doc[k] for k in ("reportId","classification","asOf","generatedAt")}) for r in doc["rows"]]
        rows=["{"+",".join(m_literal(r[c]) for c in cols)+"}" for r in merged]
        types={"int64":"Int64.Type","double":"type number","string":"type text"}
        cast="{"+",".join('{"'+c["name"]+'",'+types[c["dataType"]]+'}' for c in tab["columns"])+"}"
        m="let\n Source=#table({"+",".join(m_literal(c) for c in cols)+"},{"+",".join(rows)+"}),\n Typed=Table.TransformColumnTypes(Source,"+cast+', "en-US")\nin Typed'
        tab["partitions"][0]["source"]["expression"]=m
    label="PINNED REFERENCE - NOT LIVE SCO" if a.reference else "SCO supplier performance"
    root=a.out
    name="Northstar"
    report=name+".Report"
    dataset=name+".SemanticModel"
    dump(root,dataset+"/definition.pbism",{"$schema":schema("semanticModel/definitionProperties","1.0.0"),"version":"1.0","settings":{}})
    dump(root,dataset+"/model.bim",model)
    dump(root,report+"/definition.pbir",{"$schema":schema("report/definitionProperties","2.0.0"),"version":"4.0","datasetReference":{"byPath":{"path":"../"+dataset}}})
    de=report+"/definition/"
    dump(root,de+"version.json",{"$schema":schema("report/definition/versionMetadata","1.0.0"),"version":"2.0.0"})
    dump(root,de+"report.json",{"$schema":schema("report/definition/report","1.0.0"),"layoutOptimization":"None","themeCollection":{"baseTheme":{"name":"CY24SU06","reportVersionAtImport":"5.55","type":"SharedResources"}}})
    dump(root,de+"pages/pages.json",{"$schema":schema("report/definition/pagesMetadata","1.0.0"),"pageOrder":[PAGE],"activePageName":PAGE})
    page=de+"pages/"+PAGE+"/"
    dump(root,page+"page.json",{"$schema":schema("report/definition/page","2.0.0"),"name":PAGE,"displayName":label,"displayOption":"FitToPage","height":720,"width":1280})
    views=[
        visual("supplier_filter","slicer",20,20,350,200,{"Values":[field("supplierId")]},"Select supplier UID",0),
        visual("weighted_ratio","card",390,20,420,200,{"Values":[field("Precise On-Time","Measure")]},"Weighted on-time | "+label,1),
        visual("supplier_chart","clusteredBarChart",20,240,610,450,{"Category":[field("supplierId")],"Y":[field("Precise On-Time","Measure")]},"Supplier precise ratio",2),
        visual("supplier_table","tableEx",650,240,610,450,{"Values":[field("supplierId"),field("On Time","Measure"),field("Eligible Shipments","Measure"),field("Precise On-Time","Measure")]},"Counts and precise ratio",3),
        visual("source","tableEx",830,20,430,200,{"Values":[field("classification"),field("generatedAt"),field("reportId")]},"Report provenance",4)
    ]
    for v in views:
        dump(root,page+"visuals/"+v["name"]+"/visual.json",v)
    dump(root,name+".pbip",{"$schema":"https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json","version":"1.0","artifacts":[{"report":{"path":report}}],"settings":{"enableAutoRecovery":True}})
    assert len(list(root.rglob("visual.json")))==5
    print("PBIR_SOURCE_BUILT",label,"5 visuals",root)
if __name__=="__main__":main()
