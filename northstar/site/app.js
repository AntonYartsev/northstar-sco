"use strict";
(function () {
  const root = document.documentElement;
  const {t,fmt}=window.NorthstarI18n;
  const allowedThemes = new Set(["system", "light", "dark"]);
  const themeButtons = [...document.querySelectorAll("[data-theme-choice]")];
  const systemScheme = matchMedia("(prefers-color-scheme: dark)");
  const viewIds = ["command-center", "supply-network", "warehouse-intelligence", "impact-explorer", "analytics-workbench"];
  const state = {
    selectedEntity: null,
    relatedEntities: [],
    filters: { query: "", type: "all" },
    coordinateSystem: "EPSG:4326-working-convention; source-crs-not-declared",
    source: { id: "crunchco-locations-csv", kind: "source-dataset", freshness: "source-snapshot", qualification: "not-imported" },
    activeView: "command-center"
  };

  function publish(type) {
    window.dispatchEvent(new CustomEvent("northstar:presentation", { detail: { event: type, state: structuredClone(state) } }));
  }
  function chooseTheme(mode) {
    if (!allowedThemes.has(mode)) mode = "system";
    root.dataset.theme = mode;
    document.body.style.setProperty("color", (mode === "light" || (mode === "system" && !systemScheme.matches)) ? "#152a3c" : "#eaf4ff", "important");
    themeButtons.forEach(button => button.setAttribute("aria-pressed", String(button.dataset.themeChoice === mode)));
    try { localStorage.setItem("northstar-theme", mode); } catch (_) { /* browser storage is optional */ }
  }
  let initialTheme = new URLSearchParams(location.search).get("theme") || "system";
  try { initialTheme = allowedThemes.has(initialTheme) ? initialTheme : localStorage.getItem("northstar-theme") || "system"; } catch (_) { /* system theme remains the fallback */ }
  chooseTheme(initialTheme);
  themeButtons.forEach(button => button.addEventListener("click", () => chooseTheme(button.dataset.themeChoice)));
  systemScheme.addEventListener("change", () => { if (root.dataset.theme === "system") chooseTheme("system"); });

  const navLinks = [...document.querySelectorAll("[data-view]")];
  function activateView(id, updateHash = false) {
    if (!viewIds.includes(id)) id = "command-center";
    state.activeView = id;
    document.querySelectorAll("[data-view-panel]").forEach(panel => { panel.hidden = panel.dataset.viewPanel !== id; });
    navLinks.forEach(link => {
      if (link.dataset.view === id) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    if (updateHash && location.hash !== `#${id}`) history.pushState(null, "", `#${id}`);
    publish("view-change");
  }
  navLinks.forEach(link => link.addEventListener("click", event => { event.preventDefault(); activateView(link.dataset.view, true); }));
  document.querySelectorAll("[data-view-link]").forEach(button => button.addEventListener("click", () => activateView(button.dataset.viewLink, true)));
  window.addEventListener("popstate", () => activateView(location.hash.slice(1), false));

  const selectionText = document.querySelectorAll("[data-shared-entity]");
  function setSelection(location) {
    state.selectedEntity = location ? { uid: location.uid, type: "Location" } : null;
    document.querySelectorAll(".location-marker").forEach(marker => marker.setAttribute("aria-pressed", String(location && marker.dataset.uid === location.uid)));
    document.querySelectorAll(".location-row").forEach(row => row.setAttribute("aria-pressed", String(location && row.dataset.uid === location.uid)));
    const empty = document.getElementById("detail-empty");
    const detail = document.getElementById("location-detail");
    empty.hidden = Boolean(location);
    detail.hidden = !location;
    if (location) {
      document.getElementById("detail-title").textContent = location.name;
      detail.innerHTML = `<span class="entity-type ${typeClass(location.type)}">${escapeHTML(t(location.type))}</span><dl class="detail-fields">
        <div><dt>${escapeHTML(t("Location UID"))}</dt><dd><code>${escapeHTML(location.uid)}</code></dd></div>
        <div><dt>${escapeHTML(t("Address"))}</dt><dd>${escapeHTML(location.street)}<br>${escapeHTML(location.city)}, ${escapeHTML(location.state)} ${escapeHTML(location.postalCode)}</dd></div>
        <div><dt>${escapeHTML(t("Source status field"))}</dt><dd>${escapeHTML(location.sourceStatus)} <small>· ${escapeHTML(t("source value only"))}</small></dd></div>
        <div><dt>${escapeHTML(t("Latitude"))}</dt><dd><code>${escapeHTML(location.latitude)}</code></dd></div>
        <div><dt>${escapeHTML(t("Longitude"))}</dt><dd><code>${escapeHTML(location.longitude)}</code></dd></div>
      </dl><div class="detail-provenance"><b>${escapeHTML(t("Source dataset"))}</b><span>CrunchCo locations.csv</span><b>${escapeHTML(t("Source CRS"))}</b><span>${escapeHTML(t("WGS 84 working convention; source CRS not declared"))}</span><b>${escapeHTML(t("SCO import status"))}</b><span>${escapeHTML(t("Unknown · no import claimed"))}</span></div>`;
      document.getElementById("selected-identity").textContent = `${t("Location")} · ${location.uid}`;
      document.getElementById("selection-quality").textContent = t("Source record · SCO qualification unavailable");
      selectionText.forEach(node => { node.textContent = `${t(location.type)} · ${location.uid} · ${location.name}`; });
    } else {
      document.getElementById("detail-title").textContent = t("Location details");
      document.getElementById("selected-identity").textContent = t("No entity selected");
      document.getElementById("selection-quality").textContent = t("Selection changes presentation state only.");
      selectionText.forEach(node => { node.textContent = t("No location selected. Select a location in Supply Network to carry its identity across views."); });
    }
    publish("entity-selection");
  }
  function typeClass(type) { return `type-${String(type).toLowerCase()}`; }
  function escapeHTML(text) { return String(text ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]); }

  function renderLocations(locations) {
    const svg = document.getElementById("location-map");
    const list = document.getElementById("location-list");
    const project = (longitude, latitude) => {
      const r = Math.PI / 180, p1 = 29.5 * r, p2 = 45.5 * r, p = Number(latitude) * r;
      const n = (Math.sin(p1) + Math.sin(p2)) / 2, c = Math.cos(p1) ** 2 + 2 * n * Math.sin(p1);
      const rho = Math.sqrt(c - 2 * n * Math.sin(p)) / n, rho0 = Math.sqrt(c - 2 * n * Math.sin(23 * r)) / n;
      const theta = n * ((Number(longitude) + 96) * r);
      return [rho * Math.sin(theta), rho0 - rho * Math.cos(theta)];
    };
    const [west] = project(-124.7, 48), [east] = project(-66.95, 44.9);
    const [,north] = project(-95,49.38), [,south] = project(-81,24.52);
    const x = lon => 26 + (project(lon, 38.7)[0] - west) / (east - west) * 908;
    const y = (lon, lat) => 30 + (north - project(lon, lat)[1]) / (north - south) * 542;
    const grid = [];
    for (let lon=-120;lon<=-70;lon+=10) {
      const xx=x(lon); grid.push(`<path class="map-graticule" d="M${xx.toFixed(1)} 28V573"/>`);
    }
    for (let lat=25;lat<=50;lat+=5) {
      const yy=y(-96,lat); grid.push(`<path class="map-graticule" d="M28 ${yy.toFixed(1)}H932"/>`);
    }
    const states = (window.NORTHSTAR_STATE_SHAPES || []).map(shape => `<path class="state-shape" d="${shape.d}" aria-label="${escapeHTML(shape.name)}"/>`).join("");
    // Merge only coordinates that would visually collide at this overview scale. Every source entity remains individually selectable in the list.
    const grouped = [];
    for (const location of locations) {
      const cx=x(location.longitude), cy=y(location.longitude,location.latitude);
      const near=grouped.find(group=>Math.hypot(group.cx-cx,group.cy-cy)<21);
      if (near) near.items.push(location); else grouped.push({cx,cy,items:[location]});
    }
    svg.innerHTML = `<title>${escapeHTML(t("CrunchCo source location coordinate distribution"))}</title><desc>${escapeHTML(t("Interactive geographic context showing simplified contiguous U.S. state boundaries and source coordinates. The source coordinate system is unstated; no routes or operational conditions are shown."))}</desc><defs><linearGradient id="map-ocean" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#10233a"/><stop offset="1" stop-color="#19334a"/></linearGradient><radialGradient id="map-glow"><stop stop-color="#62d9ef" stop-opacity=".09"/><stop offset="1" stop-color="#62d9ef" stop-opacity="0"/></radialGradient></defs><rect class="map-field" x="0" y="0" width="960" height="600" rx="18"/><ellipse cx="525" cy="295" rx="430" ry="300" fill="url(#map-glow)"/>${grid.join("")}<g class="states">${states}</g><g class="location-points">${grouped.map(group => {
      if(group.items.length>1) return `<g class="location-cluster" tabindex="0" role="button" data-uid="${escapeHTML(group.items[0].uid)}" aria-pressed="false" aria-label="${escapeHTML(t("{count} nearby source locations; select {id} from {city}, {state}",{count:fmt.number(group.items.length),id:group.items[0].uid,city:group.items[0].city,state:group.items[0].state}))}" transform="translate(${group.cx.toFixed(1)} ${group.cy.toFixed(1)})"><circle class="cluster-halo" r="20"/><circle class="cluster-core" r="14"/><text x="0" y="4">${group.items.length}</text></g>`;
      const location=group.items[0];
      return `<g class="location-marker ${typeClass(location.type)}" data-uid="${escapeHTML(location.uid)}" tabindex="0" role="button" aria-pressed="false" aria-label="${escapeHTML(t("Select {type} {id}, {city}, {state}",{type:t(location.type),id:location.uid,city:location.city,state:location.state}))}" transform="translate(${group.cx.toFixed(1)} ${group.cy.toFixed(1)})"><circle class="marker-halo" r="13"/><circle class="marker-core" r="7"/><title>${escapeHTML(location.uid)} · ${escapeHTML(location.city)}, ${escapeHTML(location.state)}</title></g>`;
    }).join("")}</g>`;
    svg.querySelectorAll(".location-marker").forEach(marker => {
      const location = locations.find(item => item.uid === marker.dataset.uid);
      marker.addEventListener("click", () => setSelection(location));
      marker.addEventListener("keydown", event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setSelection(location); } });
    });
    svg.querySelectorAll(".location-cluster").forEach(marker => {
      const location=locations.find(item=>item.uid===marker.dataset.uid);
      marker.addEventListener("click",()=>setSelection(location));
      marker.addEventListener("keydown",event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();setSelection(location);}});
    });
    list.innerHTML = locations.map(location => `<button type="button" class="location-row" data-uid="${escapeHTML(location.uid)}" aria-pressed="false"><span class="row-dot ${typeClass(location.type)}"></span><span class="row-main"><b>${escapeHTML(location.name)}</b><small>${escapeHTML(location.uid)} · ${escapeHTML(location.city)}, ${escapeHTML(location.state)}</small></span><span class="entity-type ${typeClass(location.type)}">${escapeHTML(t(location.type))}</span></button>`).join("");
    list.querySelectorAll(".location-row").forEach(row => row.addEventListener("click", () => setSelection(locations.find(item => item.uid === row.dataset.uid))));
    document.getElementById("location-count").textContent = fmt.number(locations.length);
  }
  function filterLocations(locations) {
    const query = state.filters.query.trim().toLowerCase();
    const filtered = locations.filter(item => (state.filters.type === "all" || item.type.toLowerCase() === state.filters.type) && (!query || [item.uid, item.name, item.city, item.state, item.type].some(value => value.toLowerCase().includes(query))));
    renderLocations(filtered);
  }
  document.getElementById("location-filter").addEventListener("input", event => { state.filters.query = event.target.value; publish("filter-change"); fetchLocations(); });
  let sourceLocations = [];
  function fetchLocations() {
    if (Array.isArray(window.NORTHSTAR_SOURCE_LOCATIONS)) {
      sourceLocations = window.NORTHSTAR_SOURCE_LOCATIONS;
      filterLocations(sourceLocations);
    } else {
      document.getElementById("location-map").innerHTML = `<text class="map-error" x="480" y="260" text-anchor="middle">${escapeHTML(t("Source dataset unavailable"))}</text>`;
      document.getElementById("location-list").innerHTML = `<p class="inline-state">${escapeHTML(t("Could not load the bundled source file. No substitute locations were added."))}</p>`;
      document.getElementById("location-count").textContent = "0";
    }
  }
  const filter = document.getElementById("location-type-filter");
  filter.addEventListener("change", () => { state.filters.type = filter.value; publish("filter-change"); filterLocations(sourceLocations); });
  fetchLocations();

  const layerCopy = {
    storage: ["Storage layout", "Synthetic rack geometry · not a real facility"],
    humidity: ["Humidity risk layer", "Illustrative heat overlay · no environmental feed"],
    temperature: ["Temperature field", "Synthetic sensor model; no environmental feed"],
    capacity: ["Capacity layer", "Zone utilization unavailable · no SCO inventory"],
  };
  document.querySelectorAll("[data-layer]").forEach(button => button.addEventListener("click", () => {
    document.querySelectorAll("[data-layer]").forEach(item => item.setAttribute("aria-pressed", String(item === button)));
    document.querySelector(".twin-canvas").dataset.layer = button.dataset.layer;
    [document.getElementById("layer-title").textContent, document.getElementById("layer-description").textContent] = layerCopy[button.dataset.layer].map(t);
    window.NorthstarWarehouse.setLayer(button.dataset.layer);
    publish("spatial-layer-change");
  }));
  const zoneNames = {"Z-DOCK":"Receiving dock","Z-BULK":"Bulk storage","Z-PICK":"Pick area","Z-PACK":"Basket packing"};
  function inspectZone(bay){
    document.querySelectorAll(".storage-bay").forEach(item=>item.classList.toggle("is-selected",item===bay));
    document.getElementById("layer-title").textContent=`${bay.dataset.zone} · ${t(zoneNames[bay.dataset.zone])} · ${t("synthetic model")}`;
    document.getElementById("layer-description").textContent=t("SYNTHETIC DETAIL / NOT LIVE DATA");
    window.NorthstarWarehouse.select(bay.dataset.zone);
    publish("spatial-zone-inspection");
  }
  document.querySelectorAll(".storage-bay").forEach(bay => {
    bay.addEventListener("click",()=>inspectZone(bay));
    bay.addEventListener("keydown",event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();inspectZone(bay);}});
  });
  const graphCopy = {
    "purchase-order": ["Purchase order · unavailable", "Illustrative delay node · no matching operational purchase order has been verified."],
    "bom-component": ["PART016 · Gift Basket & Wrap Set", "Source BOM membership in PROD001 and PROD002 at pinned revision 90f15b9; no live pegging result."],
    "product-a": ["PROD001 · Classic Holiday Cookie Basket", "Pinned CrunchCo product and BOM identity; no live quantity or order impact."],
    "product-b": ["PROD002 · Peppermint Lovers Basket", "Pinned CrunchCo product and BOM identity; no live quantity or order impact."],
    "customer-orders": ["Customer orders · hypothetical", "Illustrative downstream links · no order relationships are loaded."],
    "business-impact": ["Revenue impact · hypothetical", "No revenue calculation or affected-customer count is qualified."],
  };
  function inspectGraphNode(node){
    document.querySelectorAll("[data-node]").forEach(item=>item.classList.toggle("is-selected",item===node));
    [document.getElementById("graph-node-title").textContent,document.getElementById("graph-node-description").textContent]=graphCopy[node.dataset.node].map(t);
    publish("hypothetical-graph-inspection");
  }
  document.querySelectorAll("[data-node]").forEach(node => {
    node.addEventListener("click",()=>inspectGraphNode(node));
    node.addEventListener("keydown",event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();inspectGraphNode(node);}});
  });
  const sequence = ["ArrowUp", "ArrowUp", "ArrowDown", "ArrowDown", "ArrowLeft", "ArrowRight", "ArrowLeft", "ArrowRight", "b", "a"];
  let sequencePosition = 0;
  const layer=document.createElement('div');
  layer.className='ns-holiday-layer';
  layer.setAttribute('aria-hidden','true');
  const message=document.getElementById('holiday-msg');
  message.append(layer);
  // A paused corner keeps its position without spending frames off screen.
  if ('IntersectionObserver' in window) {
    const visibility = new IntersectionObserver(([entry]) => {
      message.classList.toggle('offscreen', !entry.isIntersecting);
    });
    visibility.observe(message);
  }
  const reduce=matchMedia('(prefers-reduced-motion: reduce)');
  const holidayState={active:false};
  function snow(){layer.replaceChildren();if(!holidayState.active||reduce.matches)return;for(let i=0;i<25;i++){const s=document.createElement('i');s.style.setProperty('--x',`${(i*37)%101}%`);s.style.setProperty('--d',`${5+(i%9)}s`);s.style.setProperty('--delay',`${-(i%11)}s`);s.style.setProperty('--size',`${2+(i%4)}px`);layer.append(s);}}

  function celebrate() {
    holidayState.active = !holidayState.active;
    message.hidden = !holidayState.active;
    if (holidayState.active) message.scrollIntoView({block:'nearest'});
    document.getElementById('holiday').setAttribute('aria-pressed',String(holidayState.active));
    snow();
    window.dispatchEvent(new CustomEvent('northstar:holiday-state',{detail:{...holidayState}}));
  }
  reduce.addEventListener('change',snow);
  document.addEventListener('visibilitychange',()=>message.classList.toggle('paused',document.hidden));
  document.getElementById("holiday").addEventListener("click", celebrate);
  document.addEventListener("keydown", event => {
    if (event.ctrlKey || event.metaKey || event.altKey || /INPUT|TEXTAREA|SELECT/.test(event.target.tagName) || event.target.isContentEditable) return;
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
    sequencePosition = key === sequence[sequencePosition] ? sequencePosition + 1 : key === sequence[0] ? 1 : 0;
    if (sequencePosition === sequence.length) { sequencePosition = 0; celebrate(); }
  });

  const initialView = location.hash.slice(1) || new URLSearchParams(location.search).get("view");
  if (viewIds.includes(initialView)) activateView(initialView, false);
  window.NorthstarPresentation = {
    getState: () => structuredClone(state),
    selectEntity: identity => {
      const location = sourceLocations.find(item => item.uid === identity?.uid && (!identity.type || identity.type === "Location"));
      setSelection(location || null);
    },
    setFilters: filters => { if (filters.query !== undefined) state.filters.query = String(filters.query); if (filters.type !== undefined) state.filters.type = String(filters.type); document.getElementById("location-filter").value = state.filters.query; filter.value = state.filters.type; filterLocations(sourceLocations); publish("filter-change"); },
    selectView: view => activateView(view, true)
  };
  window.addEventListener("northstar:locale",()=>{
    const graphNode=document.querySelector("[data-node].is-selected");
    if(graphNode)inspectGraphNode(graphNode);
    filterLocations(sourceLocations);
    setSelection(sourceLocations.find(x=>x.uid===state.selectedEntity?.uid)||null);
    const selected=document.querySelector(".storage-bay.is-selected");
    if(selected&&window.NorthstarWarehouse.getState().zone===selected.dataset.zone)inspectZone(selected);
    else {
      const layer=document.querySelector("[data-layer][aria-pressed=true]")?.dataset.layer||"storage";
      [document.getElementById("layer-title").textContent,document.getElementById("layer-description").textContent]=layerCopy[layer].map(t);
    }
  });
  // Shareable inspection URLs set presentation state after the shared contract is ready.
  const initialParams=new URLSearchParams(location.search);
  const initialType=initialParams.get("type");
  if(["all","warehouse","supplier","customer"].includes(initialType)) window.NorthstarPresentation.setFilters({type:initialType,query:initialParams.get("q")||""});
  const initialEntity=initialParams.get("entity");
  if(initialEntity) window.NorthstarPresentation.selectEntity({uid:initialEntity,type:"Location"});
  if(initialParams.has("zone")) {
    const zone=initialParams.get("zone").toUpperCase().replace(/[^A-Z-]/g,"");
    const bay=document.querySelector(`.storage-bay[data-zone="${zone}"]`);
    if(bay) inspectZone(bay);
  }
  if(initialParams.has("node")) {
    const node=initialParams.get("node").toLowerCase().replace(/[^a-z-]/g,"");
    const graphNode=document.querySelector(`[data-node="${node}"]`);
    if(graphNode) inspectGraphNode(graphNode);
  }
})();

(() => {
  "use strict";

  const q = (selector, root = document) => root.querySelector(selector);
  const kinds = ["supplier", "expiry", "humidity", "inbound", "temperature", "capacity"];
  function targets(kind) {
    const cards = {supplier:['on-time'],humidity:['humidity'],inbound:['late','revenue'],expiry:[]};
    return [...(cards[kind] || []).map(id => q('[data-brief-metric="'+id+'"]')),
      ...document.querySelectorAll('[data-signal="'+kind+'"]')].filter(Boolean);
  }

  function deepTarget(kind) {
    if (kind === "supplier") return document.getElementById("supplier-report-panel");
    if (kind === "expiry") return q('form[data-hr-operation="expiry"]')?.closest(".panel");
    if (kind === "humidity") return q('form[data-hr-operation="humidity"]')?.closest(".panel");
    if (kind === "inbound") return q('form[data-hr-operation="actions"]')?.closest(".panel");
    return null;
  }

  function deepEligible(condition) {
    return !condition.facts.summaryOnly && condition.status === "known" && (condition.evidenceClass === "native-read" || (condition.kind === "humidity" && condition.evidenceClass === "synthetic-qualified"));
  }

  function layerFor(node, kind) {
    const className = kind === "humidity" ? "ev2-atmosphere-layer" : "ev2-state-layer";
    let layer = q("." + className, node);
    if (!layer) {
      layer = document.createElement("span");
      layer.className = className;
      layer.setAttribute("aria-hidden", "true");
      node.prepend(layer);
    }
    return layer;
  }

  function clearNode(node, kind, condition) {
    node.dataset.nsCondition = kind;
    node.dataset.nsStatus = "unknown";
    node.dataset.nsBand = "unknown";
    node.dataset.nsEvidence = condition.evidenceClass || "unknown";
    node.style.setProperty("--ns-severity", "0");
    node.style.setProperty("--ns-structure-shift", "0px");
    node.style.setProperty("--ns-structure-scale", "1");
    node.style.setProperty("--ev2-material-intensity", "0");
    node.style.setProperty("--ev2-rh-intensity", "0");
    if (kind === "humidity") node.dataset.rhBand = "unknown";
    else node.dataset.materialBand = "unknown";
    q('.ev2-material-readout[data-material-kind="' + kind + '"]', node)?.remove();
  }

  function applyCondition(condition) {
    const mapped = targets(condition.kind).map(node => ({node, deep:false}));
    const deep = deepTarget(condition.kind);
    if (deep) mapped.push({node:deep, deep:true});
    for (const entry of mapped) {
      const node = entry.node;

      if (condition.status !== "known" || (entry.deep && !deepEligible(condition))) {
        clearNode(node, condition.kind, condition);

        continue;
      }

      const severity = Math.max(0, Math.min(1, Number(condition.severity) || 0));
      node.dataset.nsCondition = condition.kind;
      node.dataset.nsStatus = "known";
      node.dataset.nsBand = condition.band;
      node.dataset.nsEvidence = condition.evidenceClass || "unclassified";
      node.style.setProperty("--ns-severity", severity.toFixed(3));
      node.style.setProperty("--ns-structure-shift", (severity * 2.2).toFixed(2) + "px");
      node.style.setProperty("--ns-structure-scale", (1 - severity * 0.004).toFixed(4));

      layerFor(node, condition.kind);
      if (condition.kind === "humidity") {
        node.dataset.atmosphere = "humidity";
        node.dataset.rhBand = condition.band;
        node.style.setProperty("--ev2-rh-intensity", severity.toFixed(3));
        node.style.setProperty("--ev2-rh", String(condition.facts?.peakRH ?? ""));
      } else {
        node.dataset.material = condition.kind;
        node.dataset.materialBand = condition.band;
        node.style.setProperty("--ev2-material-intensity", severity.toFixed(3));
      }

      if (!entry.deep && condition.kind === "humidity" && node.matches(".metric")) {
        let note = q(".ev2-material-readout",node);
        if (!note) {
          note = document.createElement("small");
          note.className = "ev2-material-readout";
          note.dataset.materialKind = "humidity";
          node.append(note);
        }
        const {fmt,t} = window.NorthstarI18n;
        note.textContent = t("Peak RH")+" "+fmt.percent(condition.facts.peakRH/100)+" · "+t("synthetic model");
      }
    }
  }

  function applyField(state) {
    const root = document.documentElement;
    const aggregate = state.aggregate || {};
    root.dataset.nsPressureBand = aggregate.pressureBand || "stable";
    root.dataset.nsDominant = aggregate.dominant || "none";
    root.dataset.nsCompound = String(aggregate.compound || 0);
    root.style.setProperty("--ns-field-pressure", Number(aggregate.pressure || 0).toFixed(3));
    root.style.setProperty("--ns-compound", String(aggregate.compound || 0));

  }

  function apply(state) {
    if (!state || state.schema !== "northstar.condition-state.v1") return;
    for (const kind of kinds) if (state.conditions?.[kind]) applyCondition(state.conditions[kind]);
    applyField(state);
  }

  function init() {

    window.addEventListener("northstar:locale", () => apply(engine.snapshot()));
    const engine = window.NorthstarConditions;
    if (engine?.snapshot) apply(engine.snapshot());
    window.addEventListener("northstar:condition-state", event => apply(event.detail));
  }

  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", init) : init();
})();
// The host admits no vendor modules. Project the existing zone identities
// into a lazy rack model and send selections through the original inspector.
(() => {
  const toggle = document.getElementById('space');
  const status = document.getElementById('space-status');
  const svg = document.getElementById('warehouse-twin');
  const bays = [...svg.querySelectorAll('.storage-bay')];
  let scene, floor, turn, legend, angle = -32;
  let zones = window.NorthstarConditions.snapshot().conditions.humidity.facts.zones || [];
  const {t,fmt} = window.NorthstarI18n;
  function sync() {
    status.textContent = t('synthetic model')+' · '+(zones.length ? 'SCO · '+t('Peak RH') : t('Not loaded'));
    if (!scene) return;
    turn.textContent = '↻ '+t('Rotate');
    for (const [i,bay] of bays.entries()) {
      const id = bay.dataset.zone;
      const cell = floor.children[i];
      const zone = zones.find(z=>z.zoneId === id);
      const peak = Math.max(...[zone?.currentRH,zone?.maxRH].filter(Number.isFinite));
      const label = id+' · SCO '+t('Peak RH')+' · '+(Number.isFinite(peak) ? fmt.percent(peak/100) : t('Not loaded'));
      cell.setAttribute('aria-label',label);
      cell.lastChild.textContent = String(i+1);
      legend.children[i].textContent = (i+1)+'  '+label;
      legend.children[i].setAttribute('aria-pressed',String(bay.classList.contains('is-selected')));
      cell.style.setProperty('--wet',Number.isFinite(peak) ? Math.min(1,Math.max(0,(peak-55)/25)) : 0);
      cell.setAttribute('aria-pressed',String(bay.classList.contains('is-selected')));
    }
  }
  function build() {
    scene = document.createElement('div');
    scene.className = 'ns-model';
    floor = document.createElement('div');
    legend = document.createElement('div');
    legend.className = 'layer-controls ns-legend';
    scene.append(floor);
    for (const bay of bays) {
      const cell = document.createElement('button');
      cell.type = 'button';
      for (let j=0;j<3;j++) {
        const rack = document.createElement('i');
        rack.setAttribute('aria-hidden','true');
        rack.append(document.createElement('span'));
        rack.style.setProperty('--offset', (j * 31 + floor.childElementCount * 17) + '%');
        rack.style.left = (9+j*30)+'%';
        cell.append(rack);
      }
      cell.append(document.createElement('bdi'));
      cell.onclick = () => {bay.dispatchEvent(new MouseEvent('click')); sync();};
      const key = document.createElement('button');
      key.type = 'button';
      key.onclick = cell.onclick;
      legend.append(key);
      floor.append(cell);
    }
    turn = document.createElement('button');
    turn.type = 'button';
    turn.onclick = () => {
      angle = (angle+90)%360;
      floor.style.setProperty('--turn',angle+'deg');
    };
    toggle.after(turn);
    svg.after(scene,legend);
  }
  function display(on) {
    if (on && !scene) build();
    if (scene) scene.hidden = turn.hidden = legend.hidden = !on;
    svg.style.display = on ? 'none' : '';
    toggle.setAttribute('aria-pressed',String(on));
    sync();
  }
  toggle.disabled = !CSS.supports('transform-style','preserve-3d') || !bays.length;
  toggle.onclick = () => display(toggle.getAttribute('aria-pressed') !== 'true');
  document.querySelectorAll('button[data-layer]').forEach(btn=>btn.addEventListener('click',()=>display(false)));
  window.addEventListener('northstar:humidity-cycle',e=>{
    zones = e.detail.zones.filter(z=>Number.isFinite(z.currentRH)||Number.isFinite(z.maxRH));
    sync();
  });
  window.addEventListener('northstar:humidity-clear',()=>{zones=[];sync();});
  window.addEventListener('northstar:locale',sync);
  sync();
})();
