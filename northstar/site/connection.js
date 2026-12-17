/* Explicit same-origin opt-in for an HTTPS deployment. No arbitrary API origins or credentials. */
window.NorthstarConnection = Object.freeze({
  operations: (location.protocol === 'http:' && location.hostname === '127.0.0.1') ||
    (location.protocol === 'https:' && document.querySelector('meta[name="northstar-operations"]')?.content === 'same-origin'),
});
