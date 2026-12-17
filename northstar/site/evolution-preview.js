(()=>{"use strict";
const p=document.querySelector("#evolution-preview"),data=window.NORTHSTAR_EVOLUTION;
if(!p||!data)return;
const fmt=window.NorthstarI18n.fmt;
const select=p.querySelector("#evo-scenario"),objective=p.querySelector("#evo-objective");
function render(){
 const s=data.scenarios[Number(select.value)],plan=s.cases[objective.value];
 p.querySelector("#evo-result").textContent=plan?fmt.number(plan.orders)+" / "+fmt.number(data.cohort)+" | "+fmt.currency(plan.valueCents/100,"USD"):"Unavailable";
 p.querySelector("#evo-baseline").textContent=fmt.number(s.cases.baseline.orders)+" / "+fmt.number(data.cohort)+" | "+fmt.currency(s.cases.baseline.valueCents/100,"USD");
 p.querySelector("#evo-mae").textContent=fmt.number(data.holdout.global,{maximumFractionDigits:2})+" h / "+fmt.number(data.holdout.committed,{maximumFractionDigits:2})+" h";
 p.querySelector("#evo-outcomes").textContent=fmt.number(data.counts.reconciliations)+" / "+fmt.number(data.counts.predictions);
 p.querySelector("#evo-repairs").textContent=fmt.number(Object.values(data.repairs).reduce((a,b)=>a+b,0));
 p.querySelector("#evo-ids").textContent=plan?plan.selectedIds.join(", "):"Unavailable";
}
for(const [i,s] of data.scenarios.entries()){const o=document.createElement("option");o.value=String(i);o.textContent=s.policy+" | "+(s.delaySupplier||"none")+" +"+s.delayDays+"d";select.append(o)}
select.value="5";select.addEventListener("change",render);objective.addEventListener("change",render);window.addEventListener("northstar:locale",render);render();
})();