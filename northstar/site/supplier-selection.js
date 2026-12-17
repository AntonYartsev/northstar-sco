/* Presentation-only handoff from pinned map identity to Anton's scenario form. */
(() => {
  const button = document.getElementById('supplier-scenario-link');
  const notice = document.getElementById('supplier-scenario-notice');
  const form = document.querySelector('form[data-hr-operation="scenario"]');
  const input = form?.querySelector('input[name="supplierId"]');
  const submit = form?.querySelector('button[type=submit]');
  const panel = form?.closest('section');
  const status = panel?.querySelector('[data-operation-status]');
  const output = panel?.querySelector('[data-operation-output]');
  if (!button || !notice || !input || !submit || !status || !output) return;
  function selectedSupplier() {
    const selected = window.NorthstarPresentation?.getState()?.selectedEntity;
    if (selected?.type !== 'Location') return null;
    const rows = window.NORTHSTAR_SOURCE_LOCATIONS || [];
    const match = rows.find(row => row.uid === selected.uid && row.type === 'Supplier');
    return match && /^[A-Za-z0-9_-]{1,64}$/.test(match.uid) ? match.uid : null;
  }
  function update() {
    button.hidden = !selectedSupplier();
    notice.textContent = '';
  }
  window.addEventListener('northstar:presentation', event => {
    if (event.detail?.event === 'entity-selection') update();
  });
  button.addEventListener('click', () => {
    const uid = selectedSupplier();
    if (!uid) return;
    const connectedHost = location.protocol === 'http:' && location.hostname === '127.0.0.1';
    if (connectedHost && submit.disabled) {
      notice.textContent = 'A scenario request is already running. Try again after it returns.';
      return;
    }
    input.value = uid;
    output.replaceChildren();
    status.textContent = connectedHost ? 'Supplier selected from source map. Choose Read SCO to run the scenario.' : 'Supplier selected from source map. Start the local host to read SCO.';
    window.NorthstarPresentation.selectView('impact-explorer');
    input.focus();
  });
  update();
})();
