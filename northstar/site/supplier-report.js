(() => {
  const button = document.getElementById("supplier-report-read");
  const status = document.getElementById("supplier-report-status");
  const output = document.getElementById("supplier-report-output");
  const analytics = document.querySelector('[data-view-panel="analytics-workbench"]');
  const heading = analytics?.querySelector(".pagehead .pill");
  const state = analytics?.querySelector(".state-panel");
  const stateTitle = state?.querySelector("h2");
  const stateDescription = state?.querySelectorAll("p")?.[2];
  const values = state?.querySelectorAll(".connection-list dd");
  if (!button || !status || !output) return;

  function showConnection(connected, asOf) {
    if (heading) heading.textContent = connected
      ? "Native supplier report connected · other feeds unverified"
      : "Native supplier report unavailable · no fallback metrics";
    if (stateTitle) stateTitle.textContent = connected
      ? "Native supplier report available" : "Analytics source unavailable";
    if (stateDescription) stateDescription.textContent = connected
      ? "Native SCO supplier report received. Other cubes, IRIS BI and operational feeds are not established by this result."
      : "No native supplier report is currently available. No substituted demo metrics are displayed.";
    if (values?.[0]) values[0].textContent = connected ? "Supplier report connected" : "Not connected";
    if (values?.[1]) values[1].textContent = "Not verified";
    if (values?.[2]) values[2].textContent = connected && asOf ? asOf : "Unknown";
  }

  if (location.protocol !== "http:" || location.hostname !== "127.0.0.1") {
    button.disabled = true;
    status.textContent = "Start the optional local analytics host to read native SCO data.";
    return;
  }
  const fields = [["supplierId","Supplier UID"],["supplierName","Supplier"],["onTime","On time"],["eligible","Eligible"],["nativeReportedPct","Native reported (%)"],["preciseRatioPct","Precise ratio (%)"]];
  button.addEventListener("click", async () => {
    output.replaceChildren();
    button.disabled = true;
    status.textContent = "Requesting native SCO data...";
    try {
      const response = await fetch("/api/hr/v1/analytics/supplier-report", {cache:"no-store",signal:AbortSignal.timeout(35000)});
      if (!response.ok) throw Error("Unavailable");
      const report = await response.json();
      if (report.schema !== "northstar.report.v1" || report.mode !== "native" ||
          report.reportType !== "supplier-performance" || !Array.isArray(report.rows) || !report.rows.length) throw Error("Invalid report");
      const meta = document.createElement("p");
      meta.textContent = "Source: "+report.source+" | As of: "+(report.asOf ?? "Unknown")+" | Generated: "+report.generatedAt;
      const table = document.createElement("table");
      const head = table.createTHead().insertRow();
      for (const [,label] of fields) {
        const th = document.createElement("th");
        th.scope = "col"; th.textContent = label; head.append(th);
      }
      const body = table.createTBody();
      for (const row of report.rows) {
        const tr = body.insertRow();
        for (const [key] of fields) tr.insertCell().textContent = row[key] ?? "Unavailable";
      }
      output.append(meta,table);
      status.textContent = report.classification;
      showConnection(true, report.asOf);
    } catch (_) {
      output.replaceChildren();
      status.textContent = "Native SCO report unavailable; no fallback metrics.";
      showConnection(false, null);
    } finally { button.disabled = false; }
  });
})();
