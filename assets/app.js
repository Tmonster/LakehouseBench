import {
  CATALOGS, DATASETS, SCALE_FACTORS, MESSINESS, ENGINES, byId, getResults,
} from "./data.js";

const MAX_COLS = 8; // one per categorical palette slot — never generate a 9th hue
const LETTERS = "ABCDEFGH";
const SVG = "http://www.w3.org/2000/svg";

// ---------------------------------------------------------------- state ----

const DEFAULT_STATE = {
  // shared by every column — set on the baseline card
  dataset: "tpch",
  scaleFactor: 10,
  messiness: "clean",
  writeEngine: "spark",
  scale: "abs",
  // per column: only catalog and read engine vary
  columns: [
    { slot: 0, catalog: "s3tables", readEngine: "duckdb" },
    { slot: 1, catalog: "lakekeeper", readEngine: "duckdb" },
    { slot: 2, catalog: "lakekeeper", readEngine: "spark" },
  ],
};

let state = loadState();

// URL format: ?d=tpch&sf=10&m=clean&w=spark&c=0.s3tables.duckdb~1.lakekeeper.duckdb
function loadState() {
  const p = new URLSearchParams(location.search);
  const dataset = p.get("d");
  const scaleFactor = Number(p.get("sf"));
  const messiness = p.get("m");
  const writeEngine = p.get("w");
  const raw = p.get("c");
  if (!raw || !byId(DATASETS, dataset) || !SCALE_FACTORS.includes(scaleFactor) ||
      !byId(MESSINESS, messiness) || !byId(ENGINES, writeEngine)) return structuredClone(DEFAULT_STATE);
  const used = new Set();
  const columns = raw.split("~").map((s) => {
    const [slot, catalog, readEngine] = s.split(".");
    return { slot: +slot, catalog, readEngine };
  }).filter((c) =>
    c.slot >= 0 && c.slot < MAX_COLS && !used.has(c.slot) && used.add(c.slot) &&
    byId(CATALOGS, c.catalog) && byId(ENGINES, c.readEngine));
  if (!columns.length) return structuredClone(DEFAULT_STATE);
  return { dataset, scaleFactor, messiness, writeEngine, scale: p.get("v") === "rel" ? "rel" : "abs", columns };
}

function saveState() {
  const c = state.columns
    .map((x) => [x.slot, x.catalog, x.readEngine].join("."))
    .join("~");
  const qs = `?d=${state.dataset}&sf=${state.scaleFactor}&m=${state.messiness}&w=${state.writeEngine}&c=${c}${state.scale === "rel" ? "&v=rel" : ""}`;
  history.replaceState(null, "", qs + location.hash);
}

// -------------------------------------------------------------- helpers ----

const color = (slot) => `var(--s${slot + 1})`;
const letter = (slot) => LETTERS[slot];
const label = (list, id) => byId(list, id).label;

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "style") n.style.cssText = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) n.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null) n.append(k);
  return n;
}
function svg(tag, attrs = {}) {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
}

function fmtSec(s) {
  if (s < 10) return s.toFixed(2);
  if (s < 100) return s.toFixed(1);
  return Math.round(s).toLocaleString();
}
function fmtTotal(s) {
  if (s < 120) return { v: fmtSec(s), u: "s" };
  if (s < 7200) return { v: (s / 60).toFixed(1), u: "min" };
  return { v: (s / 3600).toFixed(1), u: "h" };
}
const fmtRatio = (r) => `${r.toFixed(2)}×`;
function describeRatio(r) {
  if (Math.abs(r - 1) < 0.005) return "same as baseline";
  return r < 1 ? `${(1 / r).toFixed(2)}× faster` : `${r.toFixed(2)}× slower`;
}
const geomean = (xs) => Math.exp(xs.reduce((a, x) => a + Math.log(x), 0) / xs.length);

function colTitle(c) {
  return `${label(ENGINES, c.readEngine)} on ${label(CATALOGS, c.catalog)}`;
}
function sharedDesc() {
  return `${label(DATASETS, state.dataset)} SF ${state.scaleFactor} · ${label(MESSINESS, state.messiness)} metadata · written by ${label(ENGINES, state.writeEngine)}`;
}

function toast(msg) {
  let t = document.querySelector(".toast");
  if (!t) { t = el("div", { class: "toast" }); document.body.append(t); }
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.remove("show"), 1600);
}

// ------------------------------------------------------- config cards ----

function select(name, options, value, onChange, disabled = false) {
  const s = el("select", { id: name, disabled, onchange: (e) => onChange(e.target.value) },
    options.map((o) => el("option", { value: o.value, selected: String(o.value) === String(value) }, o.label)));
  return s;
}

function field(id, text, control, extra) {
  return el("div", { class: "field" }, el("label", { for: id }, text, extra), control);
}

function renderConfigs() {
  const root = document.getElementById("configs");
  root.replaceChildren();
  const engineOpts = ENGINES.map((e) => ({ value: e.id, label: e.label }));

  state.columns.forEach((c, i) => {
    const id = (k) => `c${c.slot}-${k}`;
    const set = (k, cast = (v) => v) => (v) => { c[k] = cast(v); update(); };
    const isBase = i === 0;
    // shared knobs: editable on the baseline, shown disabled elsewhere
    const shared = (k, text, opts, key = k, cast = (v) => v) =>
      field(id(k), text, select(id(k), opts, state[key], (v) => { state[key] = cast(v); update(); }, !isBase));

    const card = el("div", { class: "card config", style: `--c:${color(c.slot)}` },
      el("div", { class: "config-head" },
        el("span", { class: "swatch" }),
        el("span", { class: "config-name" }, `Column ${letter(c.slot)}`),
        isBase ? el("span", { class: "badge" }, "baseline") : null,
        state.columns.length > 1
          ? el("button", {
              class: "config-remove", title: "Remove column", "aria-label": `Remove column ${letter(c.slot)}`,
              onclick: () => { state.columns.splice(i, 1); update(); },
            }, "×")
          : null),
      field(id("catalog"), "Catalog",
        select(id("catalog"), CATALOGS.map((x) => ({ value: x.id, label: x.label })), c.catalog, set("catalog"))),
      field(id("r"), "Read engine", select(id("r"), engineOpts, c.readEngine, set("readEngine"))),
      el("div", { class: isBase ? "shared" : "shared locked-group" },
        el("div", { class: "shared-label" }, isBase ? "Shared by all columns" : "Locked to baseline"),
        shared("dataset", "Benchmark", DATASETS.map((x) => ({ value: x.id, label: x.label }))),
        el("div", { class: "field-row" },
          shared("sf", "Scale factor", SCALE_FACTORS.map((x) => ({ value: x, label: `SF ${x}` })), "scaleFactor", Number),
          shared("mess", "Metadata", MESSINESS.map((x) => ({ value: x.id, label: x.label })), "messiness")),
        shared("w", "Write engine", engineOpts, "writeEngine")),
    );
    root.append(card);
  });

  const full = state.columns.length >= MAX_COLS;
  root.append(el("button", {
    class: "add-col", disabled: full,
    title: full ? `Up to ${MAX_COLS} columns` : "Add a column (starts as a copy of the last one)",
    onclick: addColumn,
  }, el("div", {}, el("span", { class: "plus" }, "+"), full ? `Max ${MAX_COLS} columns` : "Add column")));
}

function addColumn() {
  const used = new Set(state.columns.map((c) => c.slot));
  const slot = [...Array(MAX_COLS).keys()].find((s) => !used.has(s));
  if (slot == null) return;
  const last = state.columns[state.columns.length - 1];
  state.columns.push({ ...last, slot });
  update();
  document.getElementById(`c${slot}-catalog`)?.focus();
}

// ---------------------------------------------------------------- tiles ----

function renderTiles(results) {
  const root = document.getElementById("tiles");
  const base = results[0];
  root.replaceChildren(...results.map((r, i) => {
    const total = r.rows.reduce((a, x) => a + x.seconds, 0);
    const gm = geomean(r.rows.map((x) => x.seconds));
    const ratio = geomean(r.rows.map((x, q) => x.seconds / base.rows[q].seconds));
    const t = fmtTotal(total);
    return el("div", { class: "card tile", style: `--c:${color(r.col.slot)}` },
      el("div", { class: "tile-head" }, el("span", { class: "swatch" }), `${letter(r.col.slot)} · ${colTitle(r.col)}`),
      el("div", { class: "tile-big" }, t.v, el("span", { class: "unit" }, t.u)),
      el("div", { class: "tile-meta" },
        el("span", {}, `geomean ${fmtSec(gm)} s`),
        i === 0 ? el("span", {}, "baseline") : el("span", { class: "delta" }, describeRatio(ratio)))));
  }));
}

// ---------------------------------------------------------------- chart ----

function niceTicks(max, count = 5) {
  const raw = max / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  const top = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = 0; v <= top + step / 2; v += step) ticks.push(+v.toFixed(10));
  return { ticks, top };
}

// bar with rounded data-end, square at the baseline
function barPath(x, y, w, h, r) {
  r = Math.min(r, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

function renderChart(results) {
  const rel = state.scale === "rel" && results.length > 1;
  const series = rel ? results.slice(1) : results;
  const base = results[0];
  const n = series.length;
  const nq = base.rows.length;
  const value = (r, q) => rel ? r.rows[q].seconds / base.rows[q].seconds : r.rows[q].seconds;

  // legend
  document.getElementById("legend").replaceChildren(
    ...series.map((r) => el("span", { class: "legend-item", style: `--c:${color(r.col.slot)}` },
      el("span", { class: "swatch" }), `${letter(r.col.slot)} · ${colTitle(r.col)}`)),
    ...(rel ? [el("span", { class: "legend-item" }, "– – baseline (1×)")] : []),
  );

  const H = 300, padT = 12, padB = 28, axisW = 52;
  const plotH = H - padT - padB;
  const barW = n <= 2 ? 12 : n <= 4 ? 9 : 6;
  const gap = 2;
  const groupPad = 5;
  const groupW = n * barW + (n - 1) * gap + groupPad * 2;
  const container = document.getElementById("chart");
  const available = Math.max(320, container.clientWidth - axisW - 4);
  const W = Math.max(available, groupW * nq);
  const slotW = W / nq;

  let max = 0;
  for (const r of series) for (let q = 0; q < nq; q++) max = Math.max(max, value(r, q));
  if (rel) max = Math.max(max, 1.1);
  const { ticks, top } = niceTicks(max);
  const y = (v) => padT + plotH - (v / top) * plotH;

  // fixed y-axis (stays visible while the plot scrolls)
  const axis = svg("svg", { width: axisW, height: H, "aria-hidden": "true" });
  for (const t of ticks) {
    const txt = svg("text", { x: axisW - 8, y: y(t) + 4, "text-anchor": "end" });
    txt.textContent = rel ? `${t}×` : `${t}s`;
    axis.append(txt);
  }

  const plot = svg("svg", { width: W, height: H, role: "img",
    "aria-label": `Per-query ${rel ? "runtime relative to baseline" : "runtime in seconds"}; see the results table for values.` });
  const grid = svg("g", { class: "grid" });
  for (const t of ticks.slice(1)) grid.append(svg("line", { x1: 0, x2: W, y1: y(t), y2: y(t) }));
  plot.append(grid);

  const bars = svg("g");
  const hits = svg("g");
  const labelEvery = slotW < 22 ? 5 : slotW < 34 ? 2 : 1;
  for (let q = 0; q < nq; q++) {
    const gx = q * slotW + (slotW - (n * barW + (n - 1) * gap)) / 2;
    series.forEach((r, i) => {
      const v = value(r, q);
      const yy = y(v);
      bars.append(svg("path", { d: barPath(gx + i * (barW + gap), yy, barW, padT + plotH - yy, 3), fill: color(r.col.slot) }));
    });
    if ((q + 1) % labelEvery === 0 || q === 0) {
      const t = svg("text", { x: q * slotW + slotW / 2, y: H - 8, "text-anchor": "middle", class: "axis-label" });
      t.textContent = base.rows[q].query;
      plot.append(t);
    }
    const hit = svg("rect", { class: "hit", x: q * slotW, y: padT, width: slotW, height: plotH, "data-q": q });
    hits.append(hit);
  }
  plot.append(bars);
  plot.append(svg("line", { class: "baseline", x1: 0, x2: W, y1: padT + plotH, y2: padT + plotH }));
  if (rel) plot.append(svg("line", { class: "ref-line", x1: 0, x2: W, y1: y(1), y2: y(1) }));
  plot.append(hits);

  // tooltip
  const card = container.closest(".chart-card");
  const tip = document.getElementById("tooltip");
  const show = (rect, q) => {
    hits.querySelectorAll(".on").forEach((h) => h.classList.remove("on"));
    rect.classList.add("on");
    tip.replaceChildren(
      el("h4", {}, base.rows[q].query),
      ...results.map((r, i) => el("div", { class: "tt-row" },
        el("span", { class: "swatch", style: `--c:${color(r.col.slot)}` }),
        el("span", {}, `${letter(r.col.slot)} · ${colTitle(r.col)}`),
        el("span", { class: "v" }, `${fmtSec(r.rows[q].seconds)} s`,
          i === 0 ? null : el("span", { class: "r" }, fmtRatio(r.rows[q].seconds / base.rows[q].seconds))))));
    const cb = card.getBoundingClientRect();
    const rb = rect.getBoundingClientRect();
    tip.classList.add("show");
    let left = rb.right - cb.left + 8;
    if (left + tip.offsetWidth > cb.width - 8) left = rb.left - cb.left - tip.offsetWidth - 8;
    tip.style.left = `${Math.max(8, left)}px`;
    tip.style.top = `${padT + 40}px`;
  };
  const hide = () => {
    tip.classList.remove("show");
    hits.querySelectorAll(".on").forEach((h) => h.classList.remove("on"));
  };
  hits.addEventListener("mousemove", (e) => { if (e.target.dataset.q) show(e.target, +e.target.dataset.q); });
  hits.addEventListener("mouseleave", hide);

  const wrapAxis = el("div", { style: "flex:none" });
  wrapAxis.append(axis);
  const scroll = el("div", { class: "chart-scroll", style: "flex:1;min-width:0" });
  scroll.append(plot);
  scroll.addEventListener("scroll", hide);
  container.replaceChildren(el("div", { style: "display:flex" }, wrapAxis, scroll));

  // toggle state
  document.querySelectorAll("#scale-toggle button").forEach((b) => {
    b.setAttribute("aria-checked", String(b.dataset.scale === (rel ? "rel" : "abs")));
    b.disabled = b.dataset.scale === "rel" && results.length < 2;
  });
}

// ---------------------------------------------------------------- table ----

function renderTable(results) {
  const base = results[0];
  const nq = base.rows.length;
  const table = document.getElementById("results");

  const thead = el("thead", {}, el("tr", {},
    el("th", {}, "Query"),
    results.map((r, i) => el("th", { style: `--c:${color(r.col.slot)}` },
      el("div", { class: "th-col" },
        el("span", { class: "th-title" }, el("span", { class: "swatch" }), `${letter(r.col.slot)} · ${colTitle(r.col)}`,
          i === 0 ? el("span", { class: "badge" }, "baseline") : null),
        i === 0 ? el("span", { class: "th-sub" }, "seconds") : el("span", { class: "th-sub" }, "seconds · ratio to baseline"))))));

  const tbody = el("tbody");
  for (let q = 0; q < nq; q++) {
    const vals = results.map((r) => r.rows[q].seconds);
    const best = Math.min(...vals);
    tbody.append(el("tr", {},
      el("td", { class: "q" }, base.rows[q].query),
      results.map((r, i) => el("td", { class: results.length > 1 && vals[i] === best ? "best" : "" },
        el("span", { class: "t" }, fmtSec(vals[i])),
        i === 0 ? null : el("span", { class: "ratio" }, fmtRatio(vals[i] / vals[0]))))));
  }

  const totals = results.map((r) => r.rows.reduce((a, x) => a + x.seconds, 0));
  const gms = results.map((r) => geomean(r.rows.map((x) => x.seconds)));
  const footRow = (name, vals) => el("tr", {},
    el("td", {}, name),
    vals.map((v, i) => el("td", {},
      el("span", { class: "t" }, fmtSec(v)),
      i === 0 ? null : el("span", { class: "ratio" }, fmtRatio(v / vals[0])))));
  const tfoot = el("tfoot", {}, footRow("Total", totals), footRow("Geomean", gms));

  table.replaceChildren(thead, tbody, tfoot);
}

// ----------------------------------------------------------------- csv ----

function exportCsv() {
  const results = compute();
  const esc = (s) => `"${String(s).replace(/"/g, '""')}"`;
  const header = ["query", ...results.map((r) => `${letter(r.col.slot)}: ${colTitle(r.col)} (${sharedDesc()})`)];
  const lines = [header.map(esc).join(",")];
  results[0].rows.forEach((row, q) => lines.push([row.query, ...results.map((r) => r.rows[q].seconds)].join(",")));
  const blob = new Blob([lines.join("\n")], { type: "text/csv" });
  const a = el("a", { href: URL.createObjectURL(blob), download: `catalogbench-${state.dataset}.csv` });
  a.click();
  URL.revokeObjectURL(a.href);
}

// ---------------------------------------------------------------- main ----

function compute() {
  return state.columns.map((col) => ({ col, rows: getResults({
    ...col, dataset: state.dataset, scaleFactor: state.scaleFactor,
    messiness: state.messiness, writeEngine: state.writeEngine,
  }) }));
}

function update() {
  saveState();
  document.getElementById("shared-desc").textContent = sharedDesc();
  renderConfigs();
  const results = compute();
  renderTiles(results);
  renderChart(results);
  renderTable(results);
}

function init() {
  document.getElementById("messiness-defs").replaceChildren(
    ...MESSINESS.flatMap((m) => [el("dt", {}, m.label), el("dd", {}, m.help)]));

  document.querySelectorAll("#scale-toggle button").forEach((b) =>
    b.addEventListener("click", () => { state.scale = b.dataset.scale; update(); }));

  document.getElementById("copy-link").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(location.href); toast("Link copied"); }
    catch { toast("Couldn't copy – use the address bar"); }
  });
  document.getElementById("export-csv").addEventListener("click", exportCsv);

  document.getElementById("theme-toggle").addEventListener("click", () => {
    const root = document.documentElement;
    const dark = root.dataset.theme
      ? root.dataset.theme === "dark"
      : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch {}
  });

  let rt;
  addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => renderChart(compute()), 120); });

  update();
}

init();
