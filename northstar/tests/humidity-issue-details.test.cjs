const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname,'../site/operations.js'),'utf8');

function element(tag='div') {
  const e={tag,nodeType:1,textContent:'',children:[],dataset:{},listeners:{},attributes:{},
    style:{},open:false,disabled:false,className:'',
    append(...children){this.children.push(...children);},
    replaceChildren(...children){this.children=[...children];},
    setAttribute(k,v){this.attributes[k]=v;},
    removeAttribute(k){delete this.attributes[k];},
    addEventListener(name,fn){this.listeners[name]=fn;},
    createTHead(){const head=element('thead');this.head=head;return head;},
    createTBody(){const body=element('tbody');this.body=body;return body;},
    insertRow(){const row=element('tr');row.insertCell=function(){const cell=element('td');this.append(cell);return cell;};this.append(row);return row;}
  };
  return e;
}
function descend(root,tag) {
  const found=[];
  function visit(e){if(e?.tag===tag)found.push(e);for(const c of e?.children||[])visit(c);}
  visit(root);
  return found;
}
function zone(zoneId,status,issueCount) {
  return {zoneId,status,current:{rh:95},forecast48h:{maxRH:98},
    lotsAtRisk:issueCount,openIssueUids:Array.from({length:issueCount},(_,i)=>'9C0-'+zoneId+'-UID-'+i)};
}
async function render(zones) {
  const output=element('output'),status=element('p'),button=element('button'),form=element('form'),label=element('small');
  const section={querySelector:s=>s==='[data-operation-output]'?output:s==='[data-operation-status]'?status:null};
  form.dataset.hrOperation='humidity';
  form.closest=()=>section;
  form.querySelector=s=>s==='button[type=submit]'?button:null;
  const bays=Object.fromEntries(zones.map(z=>[z.zoneId,element('g')]));
  for(const [id,b] of Object.entries(bays))b.dataset.zone=id;
  const document={
    createElement:element,
    getElementById:id=>id==='humidity-source-label'?label:null,
    querySelectorAll:selector=>selector==='form[data-hr-operation]'?[form]:
      selector==='[data-zone][data-humidity-status]'?Object.values(bays).filter(b=>b.dataset.humidityStatus):[],
    querySelector:selector=>{
      const m=selector.match(/^\.storage-bay\[data-zone="([^"]+)"\]$/);
      return m?bays[m[1]]:null;
    }
  };
  class FormData { [Symbol.iterator]() {return [][Symbol.iterator]();} }
  const data={synthetic:true,generatorVersion:'hr-humidity-synthetic-1',
    asOf:'2026-12-11T12:00:00Z',locationId:'LOC-WARE-001',zones};
  const context={document,FormData,URLSearchParams,AbortSignal:{timeout:()=>null},
    window:{NorthstarConnection:{operations:true}},
    fetch:async()=>({ok:true,status:200,json:async()=>({schema:'northstar.operation.v1',mode:'native',operation:'humidity',data})})};
  vm.runInNewContext(source,context,{timeout:2000});
  await form.listeners.submit({preventDefault(){}});
  assert.equal(status.textContent.includes('Native SCO response'),true);
  const tables=descend(output,'table');
  assert.equal(tables.length,1);
  return {rows:tables[0].body.children,bays};
}
(async()=>{
  const storm=await render([
    zone('Z-DOCK','alert',24),zone('Z-BULK','alert',14),
    zone('Z-PICK','ok',0),zone('Z-PACK','ok',0)
  ]);
  assert.equal(storm.rows.length,4);
  const details=storm.rows[0].children[5].children[0];
  assert.equal(details.tag,'details');
  assert.equal(details.children.length,1,'UID payload must be latent initially');
  assert.equal(details.children[0].tag,'summary');
  assert.equal(details.children[0].textContent,'24 open issue UIDs');
  details.open=true;details.listeners.toggle();
  assert.equal(details.children.length,2);
  assert.equal(details.children[1].children.length,24);
  assert.equal(details.children[1].children[0].children[0].textContent,'9C0-Z-DOCK-UID-0');
  details.listeners.toggle();
  assert.equal(details.children[1].children.length,24,'Repeated disclosure must not duplicate IDs');
  assert.equal(storm.rows[1].children[5].children[0].children[0].textContent,'14 open issue UIDs');
  assert.equal(storm.rows[2].children[5].textContent,'None');
  assert.equal(storm.bays['Z-DOCK'].dataset.humidityStatus,'alert');
  const calm=await render([
    zone('Z-DOCK','ok',0),zone('Z-BULK','ok',0),
    zone('Z-PICK','ok',0),zone('Z-PACK','ok',0)
  ]);
  assert.ok(calm.rows.every(row=>row.children[5].textContent==='None'));
  assert.ok(Object.values(calm.bays).every(b=>b.dataset.humidityStatus==='ok'));
  console.log('PASS humidity: storm issue counts, lazy disclosure, full UID preservation, calm reset, zone status');
})().catch(e=>{console.error(e);process.exitCode=1;});
