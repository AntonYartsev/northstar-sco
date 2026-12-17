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
      const line = x => [x.supplierId, x.delta.missedWeekBaskets, x.delta.missedWeekValue, x.delta.shortBaskets, x.firmOrdersAtRisk];
      table(output, ['Supplier UID', 'Missed-week baskets', 'Estimated USD exposure', 'Net horizon shortfall change', 'Firm orders at risk'], (data.suppliers || [data]).map(line));
      if (data.weeks) table(output, ['Week start', 'Basket UID', 'Extra shortfall', 'Estimated USD exposure'], data.weeks.map(w => [w.weekStart, w.basketId, w.extraShort, w.extraValue]));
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
})();
