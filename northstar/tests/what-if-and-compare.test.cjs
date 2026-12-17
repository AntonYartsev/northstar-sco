const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../site/operations.js'), 'utf8');

function element(tag = 'div') {
  const e = {
    tag, nodeType: 1, textContent: '', value: '', children: [], dataset: {},
    listeners: {}, attributes: {}, style: {}, disabled: false, hidden: false, className: '',
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = [...children]; },
    setAttribute(k, v) { this.attributes[k] = v; },
    removeAttribute(k) { delete this.attributes[k]; },
    addEventListener(name, fn) { this.listeners[name] = fn; },
    createTHead() { const head = element('thead'); this.head = head; return head; },
    createTBody() { const body = element('tbody'); this.body = body; return body; },
    insertRow() {
      const row = element('tr');
      row.insertCell = function () { const cell = element('td'); this.append(cell); return cell; };
      this.append(row);
      return row;
    },
  };
  return e;
}

function descend(root, pred) {
  const found = [];
  function visit(e) {
    if (e && pred(e)) found.push(e);
    for (const c of e?.children || []) visit(c);
  }
  visit(root);
  return found;
}

(async () => {
  // 1. Test Calm vs Storm comparison
  const hOutput = element('div'), hStatus = element('p'), compareBtn = element('button'), label = element('small');
  const hPanel = { querySelector: s => s === '[data-operation-output]' ? hOutput : s === '[data-operation-status]' ? hStatus : null };
  compareBtn.closest = () => hPanel;
  const bays = Object.fromEntries(['Z-DOCK', 'Z-BULK', 'Z-PICK', 'Z-PACK'].map(z => {
    const b = element('g'); b.dataset.zone = z; return [z, b];
  }));

  // 2. Test Scenario What-If single-supplier Before -> After
  const sOutput = element('div'), sStatus = element('p'), sBtn = element('button'), sForm = element('form');
  const sPanel = { querySelector: s => s === '[data-operation-output]' ? sOutput : s === '[data-operation-status]' ? sStatus : null };
  sForm.dataset.hrOperation = 'scenario';
  sForm.closest = () => sPanel;
  sForm.querySelector = s => s === 'button[type=submit]' ? sBtn : null;

  const document = {
    createElement: element,
    getElementById: id => id === 'humidity-compare-btn' ? compareBtn : id === 'humidity-source-label' ? label : null,
    querySelectorAll: sel => sel === 'form[data-hr-operation]' ? [sForm] : [],
    querySelector: sel => {
      const m = sel.match(/^\.storage-bay\[data-zone="([^"]+)"\]$/);
      return m ? bays[m[1]] : null;
    },
  };

  class FormData { [Symbol.iterator]() { return [['asOf', '2026-12-11'], ['shiftDays', '3'], ['supplierId', 'SUP-0001']][Symbol.iterator](); } }

  const compareData = {
    synthetic: true, locationId: 'LOC-WARE-001', generatorVersion: 'v1',
    baselineAsOf: '2026-12-11T06:00:00Z', targetAsOf: '2026-12-11T12:00:00Z',
    summary: { baselineLotsAtRisk: 0, targetLotsAtRisk: 38, deltaLotsAtRisk: 38, baselineAlertZones: [], targetAlertZones: ['Z-DOCK', 'Z-BULK'], targetOpenIssues: 38 },
    deltas: [
      { zoneId: 'Z-DOCK', baselineStatus: 'ok', targetStatus: 'alert', baselineRH: 45, targetRH: 98.7, deltaRH: 53.7, baselineLotsAtRisk: 0, targetLotsAtRisk: 24, deltaLotsAtRisk: 24, openIssueUids: ['ISS-1'] },
      { zoneId: 'Z-BULK', baselineStatus: 'ok', targetStatus: 'alert', baselineRH: 45, targetRH: 54.8, deltaRH: 9.8, baselineLotsAtRisk: 0, targetLotsAtRisk: 14, deltaLotsAtRisk: 14, openIssueUids: ['ISS-2'] },
      { zoneId: 'Z-PICK', baselineStatus: 'ok', targetStatus: 'ok', baselineRH: 45, targetRH: 46, deltaRH: 1.0, baselineLotsAtRisk: 0, targetLotsAtRisk: 0, deltaLotsAtRisk: 0, openIssueUids: [] },
      { zoneId: 'Z-PACK', baselineStatus: 'ok', targetStatus: 'ok', baselineRH: 45, targetRH: 46, deltaRH: 1.0, baselineLotsAtRisk: 0, targetLotsAtRisk: 0, deltaLotsAtRisk: 0, openIssueUids: [] },
    ],
  };
  const scenarioData = {
    asOf: '2026-12-11 00:00:00', supplierId: 'SUP-0001', shiftDays: 3,
    base: { shortBaskets: 3789, shortValue: 210992.11 },
    scenario: { shortBaskets: 3731, shortValue: 209417.69 },
    delta: { missedWeekBaskets: 603, missedWeekValue: 31793.97, shortBaskets: -58, shortValue: -1574.42 },
    firmOrdersAtRisk: 0,
    weeks: [{ weekStart: '2026-12-08', basketId: 'PROD004', shortBase: 123, shortScenario: 337, extraShort: 214, extraValue: 9627.86 }],
  };

  const context = {
    document, FormData, URLSearchParams, AbortSignal: { timeout: () => null },
    window: { NorthstarConnection: { operations: true } },
    fetch: async (url) => {
      if (url.includes('humidity-compare')) return { ok: true, status: 200, json: async () => ({ schema: 'northstar.operation.v1', mode: 'native', operation: 'humidity-compare', data: compareData }) };
      if (url.includes('scenario')) return { ok: true, status: 200, json: async () => ({ schema: 'northstar.operation.v1', mode: 'native', operation: 'scenario', data: scenarioData }) };
      return { ok: false, status: 404, json: async () => ({}) };
    },
  };

  vm.runInNewContext(source, context, { timeout: 2000 });
  await compareBtn.listeners.click();
  assert.equal(hStatus.textContent.includes('Calm vs Storm'), true);
  assert.equal(bays['Z-DOCK'].dataset.humidityStatus, 'alert');
  assert.equal(descend(hOutput, e => e.className === 'whatif-card').length, 3);
  assert.equal(descend(hOutput, e => e.tag === 'table').length, 1);

  await sForm.listeners.submit({ preventDefault() {} });
  assert.equal(sStatus.textContent.includes('Native SCO response'), true);
  assert.equal(descend(sOutput, e => e.className === 'whatif-card').length, 4);
  const sTables = descend(sOutput, e => e.tag === 'table');
  assert.equal(sTables.length, 2);
  assert.equal(sTables[1].body.children[0].children[2].textContent, 123);
  assert.equal(sTables[1].body.children[0].children[3].textContent, 337);

  console.log('PASS what-if-and-compare: Calm/Storm diff and Before/After scenario cards rendered');
})();
