(() => {
  const prefix = '/api/hr/v1/northstar/';
  const create = (tag, value) => { const el = document.createElement(tag); el.textContent = value ?? 'Unavailable'; return el; };
  function table(output, columns, rows) {
    const wrap = document.createElement('div'); wrap.style.overflowX = 'auto';
    const el = document.createElement('table');
    const head = el.createTHead().insertRow();
    columns.forEach(label => { const th = create('th', label); th.scope = 'col'; head.append(th); });
    const body = el.createTBody();
    rows.forEach(row => { const tr = body.insertRow(); row.forEach(v => {
      const cell = tr.insertCell();
      if (v && typeof v === 'object' && v.nodeType) cell.append(v);
      else cell.textContent = v ?? 'Unavailable';
    }); });
    wrap.append(el); output.append(wrap);
  }
  // Preserve full issue identities without rendering dozens of GUIDs until requested.
  function issueDetails(ids) {
    if (!Array.isArray(ids) || !ids.length) return 'None';
    const details = document.createElement('details');
    details.className = 'humidity-issue-details';
    details.append(create('summary', `${ids.length} open issue ${ids.length === 1 ? 'UID' : 'UIDs'}`));
    details.addEventListener('toggle', () => {
      if (!details.open || details.dataset.loaded === 'true') return;
      const list = document.createElement('ul');
      list.className = 'humidity-issue-ids';
      for (const uid of ids) {
        const item = document.createElement('li');
        item.append(create('code', uid));
        list.append(item);
      }
      details.append(list);
      details.dataset.loaded = 'true';
    });
    return details;
  }
  function resetHumidity() {
    document.querySelectorAll('[data-zone][data-humidity-status]').forEach(el => {
      el.removeAttribute('data-humidity-status'); el.setAttribute('aria-label','Inspect synthetic zone '+el.dataset.zone);
    });
    const label = document.getElementById('humidity-source-label');
    if (label) label.textContent = 'Illustrative layer only; no completed cycle loaded';
  }
  function render(output, op, data) {
    output.append(create('p', 'SCO source · As of: ' + data.asOf));
    if (op === 'expiry') {
      const l = data.lot;
      output.append(create('p', 'Product: ' + data.productId + ' · ' + (data.productName ?? 'Name unavailable')));
      output.append(create('p', 'Eligible from: ' + data.cutoff));
      table(output, ['Lot UID', 'Location UID', 'Expiry', 'Quantity', 'Unit'], [[l.lotId, l.siteLocationId, l.expirationDate, l.quantity, l.quantityUom]]);
    } else if (op === 'humidity') {
      output.append(create('p', 'Synthetic four-zone model · '+data.generatorVersion+' · '+data.locationId+' · not physical sensor readings'));
      table(output, ['Zone','Risk','Current RH (%)','48h max RH (%)','Lots at risk','Open issue UIDs'], data.zones.map(z=>[z.zoneId,z.status,z.current?.rh,z.forecast48h.maxRH,z.lotsAtRisk,issueDetails(z.openIssueUids)]));
      for (const z of data.zones) {
        const bay = document.querySelector('.storage-bay[data-zone="'+z.zoneId+'"]');
        if (bay) { bay.dataset.humidityStatus=z.status; bay.setAttribute('aria-label','Synthetic zone '+z.zoneId+'; '+z.status+'; '+z.lotsAtRisk+' lots at risk'); }
      }
      const label=document.getElementById('humidity-source-label');
      if(label) label.textContent='SCO synthetic completed cycle · '+data.asOf;
    } else if (op === 'actions') {
      const s = data.summary;
      output.append(create('p', `${s.lateLines} late inbound lines · ${s.ordersAtRisk} distinct firm orders at risk · Source line value: ${s.valueAtRisk}`));
      table(output, ['Action UID', 'Supplier', 'Part', 'Committed', 'Expected', 'Orders at risk', 'Source line value', 'Currency'], data.actions.map(a => [a.id, a.supplierId, a.partId, a.committedDate, a.expectedDate, a.ordersAtRisk, a.valueAtRisk, a.currency]));
      const impacts = data.actions.flatMap(a => a.impacted.map(i => [a.id, i.salesOrderId, i.salesOrderLineId, i.basketId, i.basketQty, i.requestShipDate]));
      if (impacts.length) table(output, ['Action UID', 'Order UID', 'Order line UID', 'Basket', 'Quantity', 'Need date'], impacts);
    } else if (op === 'scenario') {
      output.append(create('p', `Hypothetical supplier delay: +${data.shiftDays} days. Forecast exposure is not lost revenue or a firm-order failure.`));
      if (Array.isArray(data.suppliers) && data.suppliers.length) {
        const top = data.suppliers[0];
        const maxVal = Math.max(...data.suppliers.map(x => x.delta.missedWeekValue || 0), 1);
        const strip = document.createElement('div');
        strip.className = 'whatif-grid';
        const cards = [
          ['Most exposed supplier', supplierLabel(top.supplierId)],
          ['Peak missed-week USD', formatMoney(top.delta.missedWeekValue, 'USD')],
          ['Peak missed-week baskets', String(top.delta.missedWeekBaskets)],
          ['Delay tested', `+${data.shiftDays} days`],
        ];
        for (const [lbl, val] of cards) {
          const c = document.createElement('div'); c.className = 'whatif-card';
          c.append(create('small', lbl), create('strong', val));
          strip.append(c);
        }
        output.append(strip);
        const line = x => {
          const pct = Math.max(4, Math.round(100 * (x.delta.missedWeekValue || 0) / maxVal));
          const barWrap = document.createElement('div'); barWrap.className = 'whatif-bar-cell';
          const bar = document.createElement('span'); bar.className = 'whatif-bar'; bar.style.width = pct + '%';
          barWrap.append(bar, create('span', formatMoney(x.delta.missedWeekValue, 'USD')));
          const drill = create('button', `Inspect +${data.shiftDays}d →`);
          drill.type = 'button'; drill.className = 'preset-chip';
          drill.addEventListener('click', () => runPreset('scenario', {asOf: data.asOf.slice(0, 10), shiftDays: String(data.shiftDays), supplierId: x.supplierId}));
          return [supplierLabel(x.supplierId), x.delta.missedWeekBaskets, barWrap, x.delta.shortBaskets, x.firmOrdersAtRisk, drill];
        };
        table(output, ['Supplier', 'Missed-week baskets', 'Estimated USD exposure', 'Net horizon shortfall Δ', 'Firm orders at risk', 'Breakdown'], data.suppliers.map(line));
      } else {
        const strip = document.createElement('div');
        strip.className = 'whatif-grid';
        const baseShort = data.base ? `${data.base.shortBaskets} (${formatMoney(data.base.shortValue, 'USD')})` : 'Unavailable';
        const scenShort = data.scenario ? `${data.scenario.shortBaskets} (${formatMoney(data.scenario.shortValue, 'USD')})` : 'Unavailable';
        const cards = [
          ['Supplier', supplierLabel(data.supplierId)],
          ['Before (baseline shortfall)', baseShort],
          [`After (+${data.shiftDays}d delay)`, scenShort],
          ['Missed-week exposure', `+${data.delta.missedWeekBaskets} baskets · ${formatMoney(data.delta.missedWeekValue, 'USD')}`],
        ];
        for (const [lbl, val] of cards) {
          const c = document.createElement('div'); c.className = 'whatif-card';
          c.append(create('small', lbl), create('strong', val));
          strip.append(c);
        }
        output.append(strip);
        const line = x => [supplierLabel(x.supplierId), x.delta.missedWeekBaskets, formatMoney(x.delta.missedWeekValue, 'USD'), x.delta.shortBaskets, x.firmOrdersAtRisk];
        table(output, ['Supplier', 'Missed-week baskets', 'Estimated USD exposure', 'Net horizon shortfall Δ', 'Firm orders at risk'], [data].map(line));
        if (data.weeks) {
          table(output, ['Week start', 'Basket UID', 'Before (base)', `After (+${data.shiftDays}d)`, 'Extra shortfall', 'Estimated USD exposure'], data.weeks.map(w => [
            w.weekStart, w.basketId, w.shortBase ?? '—', w.shortScenario ?? '—', `+${w.extraShort}`, formatMoney(w.extraValue, 'USD'),
          ]));
        }
      }
    } else throw Error('Unknown operation');
  }
  for (const form of document.querySelectorAll('form[data-hr-operation]')) {
    const op = form.dataset.hrOperation;
    const panel = form.closest('section');
    const status = panel.querySelector('[data-operation-status]');
    const output = panel.querySelector('[data-operation-output]');
    const button = form.querySelector('button[type=submit]');
    if (!window.NorthstarConnection?.operations) {
      button.disabled = true; status.textContent = 'Start the optional local Northstar host to read SCO data.'; continue;
    }
    form.addEventListener('submit', async event => {
      event.preventDefault(); output.replaceChildren(); if(op === 'humidity') resetHumidity(); button.disabled = true;
      status.textContent = 'Requesting native SCO data...';
      try {
        const params = new URLSearchParams([...new FormData(form)].filter(([, value]) => value !== ''));
        const res = await fetch(prefix + op + '?' + params, {cache:'no-store', signal:AbortSignal.timeout(35000)});
        if (res.status === 404) {
          const missing = await res.json().catch(()=>({}));
          status.textContent = op==='expiry' && missing.status==='no-eligible-lot' ? 'No eligible lot for the requested product, location and cutoff.' :
            op==='humidity' && missing.status==='no-completed-cycle' ? 'No completed humidity cycle available.' :
            'No matching result or endpoint unavailable; verify the backend.';
          return;
        }
        if (!res.ok) throw Error('Unavailable');
        const body = await res.json();
        if (body.schema !== 'northstar.operation.v1' || body.mode !== 'native' || body.operation !== op) throw Error('Invalid response');
        render(output, op, body.data); status.textContent = 'Native SCO response · Source completeness not established by this view.';
      } catch (_) { output.replaceChildren(); if(op==='humidity') resetHumidity(); status.textContent = 'Native SCO operation unavailable; no fallback values.'; }
      finally { button.disabled = false; }
    });
  }

  function formatMoney(v, currency) {
    if (typeof v !== 'number' || !Number.isFinite(v)) return 'Unavailable';
    const prefixCur = currency === 'USD' ? '$' : (currency ? currency + ' ' : '');
    return prefixCur + Math.round(v).toLocaleString('en-US');
  }

  function runPreset(op, fields) {
    const form = document.querySelector(`form[data-hr-operation="${op}"]`);
    if (!form) return;
    if (fields) {
      for (const [k, v] of Object.entries(fields)) {
        const input = form.querySelector(`[name="${k}"]`);
        if (input && v != null) input.value = String(v);
      }
    }
    if (typeof form.requestSubmit === 'function') form.requestSubmit();
    else form.dispatchEvent(new Event('submit', {cancelable: true}));
  }

  function navigateToAction(item) {
    if (item.targetView) {
      const nav = document.querySelector(`.sidebar a[data-view="${item.targetView}"]`);
      if (nav && typeof nav.click === 'function') nav.click();
    }
    if (item.operation === 'supplier-report') {
      const readBtn = document.getElementById('supplier-report-read');
      if (readBtn && typeof readBtn.click === 'function') readBtn.click();
      return;
    }
    if (item.operation) runPreset(item.operation, item.preset || null);
  }

  function setMetric(name, value, note) {
    const card = document.querySelector(`[data-brief-metric="${name}"]`);
    if (!card) return;
    const strong = card.querySelector('strong');
    const small = card.querySelector('small');
    if (strong) strong.textContent = value;
    if (small) small.textContent = note;
  }

  function setLiveConnection(asOf) {
    const conn = document.querySelector('.connection');
    if (conn) {
      conn.classList.add('is-live');
      conn.setAttribute('aria-label', 'Connection status: SCO connected (read-only)');
      const span = conn.querySelector('span');
      if (span) span.textContent = 'SCO connected · read-only';
    }
    const cockpit = document.querySelector('.cockpit-status');
    if (cockpit) {
      cockpit.classList.add('is-live');
      const b = cockpit.querySelector('b');
      const small = cockpit.querySelector('small');
      if (b) b.textContent = 'Live SCO brief';
      if (small) small.textContent = 'Read-only · As of ' + asOf;
    }
  }

  function renderBrief(data) {
    setLiveConnection(data.asOf);
    const sup = data.supplierOnTime;
    if (sup && sup.onTimePct != null) {
      setMetric('on-time', sup.onTimePct.toFixed(1) + '%', `${sup.onTimeCount}/${sup.deliveredCount} delivered lines · ${sup.supplierCount} suppliers`);
    }
    const hum = data.humidity;
    if (hum) {
      const zoneSummary = hum.alertZones.length ? hum.alertZones.join(', ') + ' alert' : (hum.watchZones.length ? hum.watchZones.join(', ') + ' watch' : 'All 4 zones ok');
      setMetric('humidity', `${hum.lotsAtRisk} lots`, `${zoneSummary} · ${hum.openIssues} SCO issues`);
    } else {
      setMetric('humidity', 'No cycle', 'No completed humidity cycle');
    }
    const inb = data.inbound;
    if (inb) {
      setMetric('revenue', formatMoney(inb.valueAtRisk, inb.currency), `${inb.ordersAtRisk} firm orders at risk`);
      setMetric('late', String(inb.lateLines), `${inb.impactedLines} impacted inbound lines`);
    }
    const pill = document.getElementById('priority-queue-pill');
    if (pill) {
      pill.textContent = `${data.priorities.length} live signals`;
      pill.classList.remove('unavailable-pill');
      pill.classList.add('live-pill');
    }
    const container = document.getElementById('priority-queue-body');
    if (container && Array.isArray(data.priorities) && data.priorities.length) {
      const list = document.createElement('div');
      list.className = 'priority-list';
      for (const item of data.priorities) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'priority-card';
        const badge = create('span', item.severity.toUpperCase());
        badge.className = 'priority-badge sev-' + item.severity;
        const body = document.createElement('div');
        body.append(create('b', item.title), create('small', item.detail));
        const arrow = create('span', '→');
        arrow.className = 'priority-arrow';
        btn.append(badge, body, arrow);
        btn.addEventListener('click', () => navigateToAction(item));
        list.append(btn);
      }
      container.replaceChildren(list);
    }
  }

  let worstSupplierFromBrief = null;
  const supplierNames = new Map();

  function supplierLabel(uid) {
    const name = supplierNames.get(uid);
    return name && name !== uid ? `${name} (${uid})` : (uid ?? 'Unavailable');
  }

  async function hydrateBrief() {
    if (!window.NorthstarConnection?.operations) return;
    if (!document.getElementById('priority-queue-body') && !document.querySelector('[data-brief-metric]')) return;
    function renderHumidityCompare(output, data) {
    const s = data.summary;
    output.append(create('p', `Read-only SCO cycle diff · Calm (${data.baselineAsOf}) → Storm (${data.targetAsOf}) · ${data.locationId}`));
    const strip = document.createElement('div');
    strip.className = 'whatif-grid';
    const cards = [
      ['Lots at risk (Calm → Storm)', `${s.baselineLotsAtRisk} → ${s.targetLotsAtRisk} (${s.deltaLotsAtRisk >= 0 ? '+' : ''}${s.deltaLotsAtRisk})`],
      ['Alert zones', `${s.baselineAlertZones.length} → ${s.targetAlertZones.length}${s.targetAlertZones.length ? ' (' + s.targetAlertZones.join(', ') + ')' : ''}`],
      ['Open SCO issues (Storm)', String(s.targetOpenIssues)],
    ];
    for (const [lbl, val] of cards) {
      const c = document.createElement('div'); c.className = 'whatif-card';
      c.append(create('small', lbl), create('strong', val));
      strip.append(c);
    }
    output.append(strip);
    table(output,
      ['Zone', 'Status (Calm → Storm)', 'RH % (Calm → Storm)', 'ΔRH (%)', 'Lots at risk (Calm → Storm)', 'Storm open issue UIDs'],
      data.deltas.map(d => [
        d.zoneId,
        `${d.baselineStatus} → ${d.targetStatus}`,
        `${d.baselineRH ?? '—'} → ${d.targetRH ?? '—'}`,
        d.deltaRH == null ? '—' : `${d.deltaRH >= 0 ? '+' : ''}${d.deltaRH}`,
        `${d.baselineLotsAtRisk} → ${d.targetLotsAtRisk} (${d.deltaLotsAtRisk >= 0 ? '+' : ''}${d.deltaLotsAtRisk})`,
        issueDetails(d.openIssueUids),
      ]),
    );
    for (const d of data.deltas) {
      const bay = document.querySelector('.storage-bay[data-zone="' + d.zoneId + '"]');
      if (bay) {
        bay.dataset.humidityStatus = d.targetStatus;
        bay.setAttribute('aria-label', `Synthetic zone ${d.zoneId}; ${d.targetStatus}; ${d.targetLotsAtRisk} lots at risk`);
      }
    }
    const label = document.getElementById('humidity-source-label');
    if (label) label.textContent = `SCO Calm → Storm diff · ${data.targetAsOf}`;
  }

  const compareBtn = document.getElementById('humidity-compare-btn');
  if (compareBtn) {
    if (!window.NorthstarConnection?.operations) {
      compareBtn.disabled = true;
    } else {
      compareBtn.addEventListener('click', async () => {
        const panel = compareBtn.closest('section');
        const status = panel?.querySelector('[data-operation-status]');
        const output = panel?.querySelector('[data-operation-output]');
        if (!status || !output) return;
        output.replaceChildren(); resetHumidity(); compareBtn.disabled = true;
        status.textContent = 'Comparing Calm (06:00) vs Storm (12:00) cycles in SCO...';
        try {
          const res = await fetch(prefix + 'humidity-compare', {cache: 'no-store', signal: AbortSignal.timeout(35000)});
          if (res.status === 404) {
            status.textContent = 'One or both humidity cycles (06:00 / 12:00) have not been computed in SCO.';
            return;
          }
          if (!res.ok) throw Error('Unavailable');
          const body = await res.json();
          if (body.schema !== 'northstar.operation.v1' || body.mode !== 'native' || body.operation !== 'humidity-compare') throw Error('Invalid response');
          renderHumidityCompare(output, body.data);
          status.textContent = 'Native SCO Calm vs Storm comparison · read-only.';
        } catch (_) {
          output.replaceChildren(); resetHumidity();
          status.textContent = 'Native SCO humidity comparison unavailable; no fallback values.';
        } finally {
          compareBtn.disabled = false;
        }
      });
    }
  }

  const refreshBtn = document.getElementById('brief-refresh');
    if (refreshBtn) { refreshBtn.hidden = false; refreshBtn.disabled = true; }
    try {
      const res = await fetch(prefix + 'brief', {cache: 'no-store', signal: AbortSignal.timeout(35000)});
      if (!res.ok) return;
      const body = await res.json();
      if (body.schema !== 'northstar.operation.v1' || body.mode !== 'native' || body.operation !== 'brief') return;
      worstSupplierFromBrief = body.data?.supplierOnTime?.worstSupplier || null;
      renderBrief(body.data);
    } catch (_) { /* keep honest disconnected state */ }
    finally { if (refreshBtn) refreshBtn.disabled = false; }
  }

  function fillDatalist(id, items) {
    const dl = document.getElementById(id);
    if (!dl || !Array.isArray(items)) return;
    const opts = items.map(it => {
      const opt = document.createElement('option');
      opt.value = it.uid;
      opt.textContent = it.name && it.name !== it.uid ? `${it.uid} — ${it.name}` : it.uid;
      return opt;
    });
    dl.replaceChildren(...opts);
  }

  function renderPresets(op, items) {
    const bar = document.querySelector(`[data-hr-presets="${op}"]`);
    if (!bar || !items.length) return;
    const nodes = [create('span', 'Quick presets:')];
    for (const item of items) {
      const btn = create('button', item.label);
      btn.type = 'button';
      btn.className = 'preset-chip';
      btn.addEventListener('click', () => runPreset(op, item.fields));
      nodes.push(btn);
    }
    bar.replaceChildren(...nodes);
  }

  async function hydrateCatalog() {
    if (!window.NorthstarConnection?.operations) return;
    if (!document.getElementById('hr-products-list') && !document.querySelector('[data-hr-presets]')) return;
    try {
      const res = await fetch(prefix + 'catalog', {cache: 'no-store', signal: AbortSignal.timeout(35000)});
      if (!res.ok) return;
      const body = await res.json();
      if (body.schema !== 'northstar.operation.v1' || body.mode !== 'native' || body.operation !== 'catalog') return;
      const d = body.data || {};
      fillDatalist('hr-products-list', d.products);
      fillDatalist('hr-locations-list', d.locations);
      fillDatalist('hr-suppliers-list', d.suppliers);
      for (const s of (Array.isArray(d.suppliers) ? d.suppliers : [])) {
        if (s && s.uid && s.name) supplierNames.set(s.uid, s.name);
      }

      const products = Array.isArray(d.products) ? d.products : [];
      const expiryPicks = products.filter(p => p.uid === 'PART004').concat(products.filter(p => p.uid !== 'PART004')).slice(0, 3);
      if (expiryPicks.length) {
        renderPresets('expiry', expiryPicks.map(p => ({
          label: p.uid,
          fields: {productId: p.uid, locationId: 'LOC-WARE-001', asOf: '2026-12-11'},
        })));
      }
      renderPresets('actions', [
        {label: 'Current (0d)', fields: {asOf: '2026-12-11', shiftDays: '0'}},
        {label: '+3d shift', fields: {asOf: '2026-12-11', shiftDays: '3'}},
      ]);
      const suppliers = Array.isArray(d.suppliers) ? d.suppliers : [];
      const scenarioPresets = [
        {label: 'All suppliers (+3d)', fields: {asOf: '2026-12-11', shiftDays: '3', supplierId: ''}},
        {label: 'All suppliers (+7d)', fields: {asOf: '2026-12-11', shiftDays: '7', supplierId: ''}},
      ];
      const highlightSup = worstSupplierFromBrief || suppliers[0];
      if (highlightSup) {
        scenarioPresets.push({
          label: `${highlightSup.name || highlightSup.uid} (+3d)`,
          fields: {asOf: '2026-12-11', shiftDays: '3', supplierId: highlightSup.uid},
        });
      }
      renderPresets('scenario', scenarioPresets);
    } catch (_) { /* optional enhancement; forms remain usable manually */ }
  }

  function renderHumidityCompare(output, data) {
    const s = data.summary;
    output.append(create('p', `Read-only SCO cycle diff · Calm (${data.baselineAsOf}) → Storm (${data.targetAsOf}) · ${data.locationId}`));
    const strip = document.createElement('div');
    strip.className = 'whatif-grid';
    const cards = [
      ['Lots at risk (Calm → Storm)', `${s.baselineLotsAtRisk} → ${s.targetLotsAtRisk} (${s.deltaLotsAtRisk >= 0 ? '+' : ''}${s.deltaLotsAtRisk})`],
      ['Alert zones', `${s.baselineAlertZones.length} → ${s.targetAlertZones.length}${s.targetAlertZones.length ? ' (' + s.targetAlertZones.join(', ') + ')' : ''}`],
      ['Open SCO issues (Storm)', String(s.targetOpenIssues)],
    ];
    for (const [lbl, val] of cards) {
      const c = document.createElement('div'); c.className = 'whatif-card';
      c.append(create('small', lbl), create('strong', val));
      strip.append(c);
    }
    output.append(strip);
    table(output,
      ['Zone', 'Status (Calm → Storm)', 'RH % (Calm → Storm)', 'ΔRH (%)', 'Lots at risk (Calm → Storm)', 'Storm open issue UIDs'],
      data.deltas.map(d => [
        d.zoneId,
        `${d.baselineStatus} → ${d.targetStatus}`,
        `${d.baselineRH ?? '—'} → ${d.targetRH ?? '—'}`,
        d.deltaRH == null ? '—' : `${d.deltaRH >= 0 ? '+' : ''}${d.deltaRH}`,
        `${d.baselineLotsAtRisk} → ${d.targetLotsAtRisk} (${d.deltaLotsAtRisk >= 0 ? '+' : ''}${d.deltaLotsAtRisk})`,
        issueDetails(d.openIssueUids),
      ]),
    );
    for (const d of data.deltas) {
      const bay = document.querySelector('.storage-bay[data-zone="' + d.zoneId + '"]');
      if (bay) {
        bay.dataset.humidityStatus = d.targetStatus;
        bay.setAttribute('aria-label', `Synthetic zone ${d.zoneId}; ${d.targetStatus}; ${d.targetLotsAtRisk} lots at risk`);
      }
    }
    const label = document.getElementById('humidity-source-label');
    if (label) label.textContent = `SCO Calm → Storm diff · ${data.targetAsOf}`;
  }

  const compareBtn = document.getElementById('humidity-compare-btn');
  if (compareBtn) {
    if (!window.NorthstarConnection?.operations) {
      compareBtn.disabled = true;
    } else {
      compareBtn.addEventListener('click', async () => {
        const panel = compareBtn.closest('section');
        const status = panel?.querySelector('[data-operation-status]');
        const output = panel?.querySelector('[data-operation-output]');
        if (!status || !output) return;
        output.replaceChildren(); resetHumidity(); compareBtn.disabled = true;
        status.textContent = 'Comparing Calm (06:00) vs Storm (12:00) cycles in SCO...';
        try {
          const res = await fetch(prefix + 'humidity-compare', {cache: 'no-store', signal: AbortSignal.timeout(35000)});
          if (res.status === 404) {
            status.textContent = 'One or both humidity cycles (06:00 / 12:00) have not been computed in SCO.';
            return;
          }
          if (!res.ok) throw Error('Unavailable');
          const body = await res.json();
          if (body.schema !== 'northstar.operation.v1' || body.mode !== 'native' || body.operation !== 'humidity-compare') throw Error('Invalid response');
          renderHumidityCompare(output, body.data);
          status.textContent = 'Native SCO Calm vs Storm comparison · read-only.';
        } catch (_) {
          output.replaceChildren(); resetHumidity();
          status.textContent = 'Native SCO humidity comparison unavailable; no fallback values.';
        } finally {
          compareBtn.disabled = false;
        }
      });
    }
  }

  const refreshBtn = document.getElementById('brief-refresh');
  if (refreshBtn && window.NorthstarConnection?.operations) {
    refreshBtn.addEventListener('click', () => { hydrateBrief(); });
  }
  hydrateBrief().then(() => hydrateCatalog());
})();
