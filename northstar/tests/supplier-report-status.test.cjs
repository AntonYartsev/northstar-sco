const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../site/supplier-report.js"), "utf8");
function element() {
  return {textContent:"",disabled:false,children:[],replaceChildren(...items){this.children=items;},append(...items){this.children.push(...items);},
    createTHead(){return {insertRow(){return {append(){}}}};},
    createTBody(){return {insertRow(){return {insertCell(){return {textContent:""}}}}};},
    addEventListener(event,fn){this.click=fn;}};
}
async function run(reply) {
  const button=element(),status=element(),output=element(),heading=element(),title=element(),desc=element();
  const values=[element(),element(),element()];
  const state={querySelector(q){return q==="h2"?title:null;},querySelectorAll(){return q=>q;}}; // replaced below
  state.querySelectorAll=()=>[element(),element(),desc];
  state.querySelector=q=>q==="h2"?title:{};
  state.querySelectorAll=q=>q===".connection-list dd"?values:[element(),element(),desc];
  const analytics={querySelector:q=>q===".pagehead .pill"?heading:q===".state-panel"?state:null};
  const document={getElementById:id=>({"supplier-report-read":button,"supplier-report-status":status,"supplier-report-output":output})[id],
    querySelector:q=>q==='[data-view-panel="analytics-workbench"]'?analytics:null,
    createElement:()=>element()};
  const context={document,location:{protocol:"http:",hostname:"127.0.0.1"},AbortSignal:{timeout:()=>({})},fetch:async()=>reply};
  vm.runInNewContext(source,context);
  await button.click();
  return {button,status,output,heading,title,desc,values};
}
(async()=>{
  const ok=await run({ok:true,json:async()=>({schema:"northstar.report.v1",mode:"native",reportType:"supplier-performance",rows:[{supplierId:"SUP-0001"}],source:"SCO",generatedAt:"now",asOf:null,classification:"Native SCO Business KPI; live source"})});
  assert.match(ok.heading.textContent,/connected/);
  assert.match(ok.values[0].textContent,/connected/);
  assert.equal(ok.values[1].textContent,"Not verified");
  assert.equal(ok.values[2].textContent,"Unknown");
  assert.equal(ok.output.children.length,2);
  const fail=await run({ok:false});
  assert.match(fail.heading.textContent,/unavailable/);
  assert.equal(fail.values[0].textContent,"Not connected");
  assert.equal(fail.output.children.length,0);
  assert.equal(fail.button.disabled,false);
  console.log("PASS: supplier success/failure status, provenance freshness, no fallback");
})().catch(e=>{console.error(e);process.exitCode=1;});
