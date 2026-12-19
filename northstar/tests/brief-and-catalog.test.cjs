const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../site/operations.js'), 'utf8');

function element(tag = 'div') {
  const classes = new Set();
  const e = {
    tag, nodeType: 1, textContent: '', value: '', children: [], dataset: {},
    listeners: {}, attributes: {}, style: {}, disabled: false, hidden: false, className: '',
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      has(c) { return classes.has(c); },
    },
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = [...children]; },
    setAttribute(k, v) { this.attributes[k] = v; },
    removeAttribute(k) { delete this.attributes[k]; },
    addEventListener(name, fn) { this.listeners[name] = fn; },
    querySelector(sel) {
      if (sel === 'strong') return this.children.find(c => c.tag === 'strong') || null;
      if (sel === 'small') return this.children.find(c => c.tag === 'small') || null;
      if (sel === 'span') return this.children.find(c => c.tag === 'span') || null;
      if (sel === 'b') return this.children.find(c => c.tag === 'b') || null;
      return null;
    },
  };
  return e;
}

function metricCard() {
  const card = element('article');
  card.append(element('strong'), element('small'));
  return card;
}

(async () => {
  const metrics = {
    'on-time': metricCard(),
    'humidity': metricCard(),
    'revenue': metricCard(),
    'late': metricCard(),
  };
  const pqBody = element('div');
  const pqPill = element('span');
  const refreshBtn = element('button');
  refreshBtn.hidden = true;
  const conn = element('div'); conn.append(element('span'));
  const cockpit = element('div'); cockpit.append(element('b'), element('small'));
  const datalists = {
    'hr-products-list': element('datalist'),
    'hr-locations-list': element('datalist'),
    'hr-suppliers-list': element('datalist'),
  };
  const presetBars = {
    expiry: element('div'),
    actions: element('div'),
    scenario: element('div'),
  };

  const document = {
    createElement: element,
    getElementById(id) {
      if (id === 'priority-queue-body') return pqBody;
      if (id === 'priority-queue-pill') return pqPill;
      if (id === 'brief-refresh') return refreshBtn;
      return datalists[id] || null;
    },
    querySelectorAll() { return []; },
    querySelector(sel) {
      if (sel === '.connection') return conn;
      if (sel === '.cockpit-status') return cockpit;
      if (sel === '[data-brief-metric]') return metrics['on-time'];
      if (sel === '[data-hr-presets]') return presetBars.expiry;
      const mMetric = sel.match(/^\[data-brief-metric="([^"]+)"\]$/);
      if (mMetric) return metrics[mMetric[1]] || null;
      const mPreset = sel.match(/^\[data-hr-presets="([^"]+)"\]$/);
      if (mPreset) return presetBars[mPreset[1]] || null;
      return null;
    },
  };

  const briefPayload = {
    schema: 'northstar.operation.v1', mode: 'native', operation: 'brief', source: 'SCO',
    data: {
      asOf: '2026-12-11 00:00:00',
      supplierOnTime: { onTimeCount: 994, deliveredCount: 1667, onTimePct: 59.63, supplierCount: 6, worstSupplier: { uid: 'SUP-0002', name: 'Golden Oven Bakery', onTime: 170, delivered: 313, onTimePct: 54.31 } },
      humidity: { asOf: '2026-12-11T12:00:00Z', status: 'alert', alertZones: ['Z-DOCK', 'Z-BULK'], watchZones: [], lotsAtRisk: 38, openIssues: 38, synthetic: true },
      inbound: { lateLines: 45, impactedLines: 12, ordersAtRisk: 18, valueAtRisk: 124500, currency: 'USD' },
      priorities: [
        { severity: 'high', category: 'humidity', title: 'Humidity alert in Z-DOCK, Z-BULK', detail: '38 lots at risk · 38 open SCO issues', targetView: 'warehouse-intelligence', operation: 'humidity' },
        { severity: 'high', category: 'inbound', title: 'Late inbound: 45 lines (18 orders at risk)', detail: 'Top exposure: SUP-0002', targetView: 'impact-explorer', operation: 'actions' },
      ],
    },
  };
  const catalogPayload = {
    schema: 'northstar.operation.v1', mode: 'native', operation: 'catalog', source: 'SCO',
    data: {
      products: [{ uid: 'PART004', name: 'Dark Chocolate' }, { uid: 'PART001', name: 'Butter' }],
      locations: [{ uid: 'LOC-WARE-001', name: 'Main Warehouse' }],
      suppliers: [{ uid: 'SUP-0002', name: 'Golden Oven Bakery' }],
    },
  };

  const fetched = [];
  let briefOk = true;
  const context = {
    document, URLSearchParams, AbortSignal: { timeout: () => null },
    window: { NorthstarConnection: { operations: true } },
    fetch: async (url) => {
      fetched.push(url);
      if (url.endsWith('/brief')) return briefOk ? { ok: true, status: 200, json: async () => briefPayload } : { ok: false, status: 503, json: async () => ({}) };
      if (url.endsWith('/catalog')) return { ok: true, status: 200, json: async () => catalogPayload };
      return { ok: false, status: 404, json: async () => ({}) };
    },
  };

  vm.runInNewContext(source, context, { timeout: 2000 });
  await new Promise(r => setTimeout(r, 20));

  assert.deepEqual(fetched, ['/api/hr/v1/northstar/brief', '/api/hr/v1/northstar/catalog']);
  assert.equal(metrics['on-time'].querySelector('strong').textContent, '59.6%');
  assert.equal(metrics['humidity'].querySelector('strong').textContent, '38 lots');
  assert.equal(metrics['revenue'].querySelector('strong').textContent, '$124,500');
  assert.equal(metrics['late'].querySelector('strong').textContent, '45');
  assert.equal(pqPill.textContent, '2 live signals');
  assert.equal(pqBody.children[0].children.length, 2);
  assert.equal(refreshBtn.hidden, false);
  assert.equal(conn.classList.has('is-live'), true);
  assert.equal(datalists['hr-products-list'].children.length, 2);
  assert.equal(datalists['hr-products-list'].children[0].value, 'PART004');
  assert.equal(datalists['hr-suppliers-list'].children.length, 1);
  assert.ok(presetBars.expiry.children.length >= 3, 'Expiry presets rendered');
  assert.ok(presetBars.scenario.children.length >= 4, 'Scenario presets rendered');

  // A failed refresh must not leave stale live values or a "connecting" label.
  briefOk = false;
  refreshBtn.listeners.click();
  await new Promise(r => setTimeout(r, 20));
  assert.equal(metrics['revenue'].querySelector('strong').textContent, '—');
  assert.equal(metrics['revenue'].querySelector('small').textContent, 'Unavailable · SCO disconnected');
  assert.equal(conn.classList.has('is-live'), false);
  assert.equal(conn.querySelector('span').textContent, 'SCO not connected');
  assert.equal(pqPill.textContent, 'Unavailable');
  assert.equal(pqPill.classList.has('live-pill'), false);
  assert.equal(pqBody.children.length, 1);
  assert.equal(pqBody.children[0].textContent, 'Priority queue unavailable · SCO disconnected');

  console.log('PASS brief-and-catalog: live metrics, priority queue, datalists, presets hydrated; failed refresh shows disconnected');
})();
