(() => {
  "use strict";
  const {t,fmt}=window.NorthstarI18n;
  const layouts = {
    "Z-DOCK": ["Receiving", "Inspection", "Staging"],
    "Z-BULK": ["Reserve", "Storage", "Replenishment"],
    "Z-PICK": ["Pick faces", "Consolidation", "Transfer"],
    "Z-PACK": ["Assembly", "Packing", "Dispatch"]
  };
  const keys = Object.keys(layouts);
  const detail = document.getElementById("zone-detail");
  const regions = document.getElementById("zone-regions");
  const tooltip = document.getElementById("zone-tooltip");
  const floating=document.createElement("div");
  floating.className="zone-floating-tip";floating.hidden=true;floating.setAttribute("aria-hidden","true");document.body.append(floating);
  function showTip(el,text){
    floating.textContent=text;floating.hidden=false;
    const rect=el.getBoundingClientRect(), w=floating.offsetWidth,h=floating.offsetHeight;
    floating.style.left=Math.max(8,Math.min(rect.left,innerWidth-w-8))+"px";
    floating.style.top=Math.max(8,rect.bottom+h+8<innerHeight?rect.bottom+6:rect.top-h-6)+"px";
  }
  const hideTip=()=>{floating.hidden=true;};
  window.addEventListener("scroll",hideTip,true);
  window.addEventListener("resize",hideTip);
  let zone = null, layer = "storage";
  const model = id => layouts[id].map((name,r) => ({
    id: id + "-R" + (r+1), name,
    cells: Array.from({length:6},(_,m)=>{
      const n=keys.indexOf(id)*18+r*6+m;
      return {id:id+"-R"+(r+1)+"-M"+(m+1), humidity:42+(n*13)%39, temperature:12+(n*7)%13, slots:16, occupied:(n*11+3)%17};
    })
  }));
  const summary = cells => {
    const total = key => cells.reduce((s,c)=>s+c[key],0);
    return {humidity:Math.round(total("humidity")/cells.length),temperature:Math.round(total("temperature")/cells.length),slots:total("slots"),occupied:total("occupied")};
  };
  function describe(name,c){
    return t(name)+" | "+t("Synthetic")+" | "+t("RH")+" "+fmt.percent(c.humidity/100)+" | "+fmt.number(c.temperature,{style:"unit",unit:"celsius"})+" | "+fmt.number(c.occupied)+"/"+fmt.number(c.slots)+" "+t("modeled slots");
  }
  function bindInspection(el,text){
    el.setAttribute("aria-label",text);
    for(const event of ["pointerenter","focus","click"]) el.addEventListener(event,()=>{tooltip.textContent=text;showTip(el,text);});
    for(const event of ["pointerleave","blur"]) el.addEventListener(event,hideTip);
  }
  function render(){
    hideTip();regions.replaceChildren();
    if(!zone)return;
    const data=model(zone);
    document.getElementById("zone-detail-title").textContent=zone+" / "+t("functional regions");
    tooltip.textContent=describe(zone,summary(data.flatMap(r=>r.cells)));
    for(const region of data){
      const section=document.createElement("section");
      section.className="functional-region";
      section.dataset.region=region.id;
      const heading=document.createElement("button");
      heading.type="button"; heading.className="region-heading"; heading.textContent=t(region.name);
      bindInspection(heading,describe(region.name,summary(region.cells)));
      section.append(heading);
      const grid=document.createElement("div"); grid.className="micro-grid";
      for(const cell of region.cells){
        const button=document.createElement("button");button.type="button";button.className="micro-zone";
        button.dataset.micro=cell.id;
        button.style.setProperty("--rh",String(cell.humidity/100));
        button.style.setProperty("--heat",String((cell.temperature-10)/16));
        const label=document.createElement("span");label.textContent=cell.id.split("-").slice(-1)[0];button.append(label);
        const field=document.createElement("span");field.className="capacity-field";
        const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
        svg.setAttribute("viewBox","0 0 40 40");
        svg.setAttribute("aria-hidden","true");
        const paths=["",""];
        for(let i=0;i<cell.slots;i++){
          const x=(i%4)*10+1,y=Math.floor(i/4)*10+1;
          paths[i<cell.occupied?1:0]+="M"+x+" "+y+"h8v8h-8z";
        }
        for(const [i,geometry] of paths.entries()){
          const path=document.createElementNS("http://www.w3.org/2000/svg","path");
          path.setAttribute("d",geometry);path.setAttribute("class",i?"occupied":"vacant");svg.append(path);
        }
        svg.dataset.slots=String(cell.slots);svg.dataset.occupied=String(cell.occupied);
        field.append(svg);
        button.append(field);bindInspection(button,describe(cell.id,cell));grid.append(button);
      }
      section.append(grid);regions.append(section);
    }
    detail.dataset.layer=layer;
  }
  for(const bay of document.querySelectorAll(".storage-bay")){
    const id=bay.dataset.zone;
    if(!layouts[id])continue;
    const getText=()=>describe(id,summary(model(id).flatMap(r=>r.cells)));
    const text=getText();
    bay.setAttribute("aria-label",text);
    const title=document.createElementNS("http://www.w3.org/2000/svg","title");title.textContent=text;bay.append(title);
    bay.addEventListener("pointerenter",()=>{const text=getText();if(!detail.hidden)tooltip.textContent=text;showTip(bay,text);});
    bay.addEventListener("pointerleave",hideTip);
    window.addEventListener("northstar:locale",()=>{const text=getText();bay.setAttribute("aria-label",text);title.textContent=text;});
  }
  document.getElementById("zone-close").addEventListener("click",()=>{hideTip();zone=null;detail.hidden=true;regions.replaceChildren();});
  window.addEventListener("northstar:locale",()=>{hideTip();if(zone)render();});
  window.NorthstarWarehouse={
    select(id){if(!layouts[id])return;zone=id;detail.hidden=false;render();},
    setLayer(value){layer=value;detail.dataset.layer=value;},
    getState(){return {zone,layer,synthetic:true,regions:zone?model(zone):[]};}
  };
})();
