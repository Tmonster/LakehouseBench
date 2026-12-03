// Benchmark option catalog + result source.
//
// Everything the UI needs to know about the knobs lives here. When real
// benchmark runs exist, replace `getResults()` with a lookup into the
// published results (e.g. results/<run-id>.json) — the UI only depends on
// its return shape: [{ query: "Q1", seconds: 1.23 }, ...].

export const CATALOGS = [
  { id: "s3tables", label: "AWS S3 Tables", latencyMs: 55 },
  { id: "glue", label: "AWS Glue", latencyMs: 70 },
  { id: "unity", label: "Unity Catalog", latencyMs: 45 },
  { id: "polaris", label: "Apache Polaris", latencyMs: 35 },
  { id: "lakekeeper", label: "Lakekeeper", latencyMs: 25 },
  { id: "nessie", label: "Project Nessie", latencyMs: 40 },
];

export const DATASETS = [
  { id: "tpch", label: "TPC-H", queries: 22 },
  { id: "tpcds", label: "TPC-DS", queries: 99 },
];

export const SCALE_FACTORS = [1, 10, 100, 1000];

export const MESSINESS = [
  {
    id: "clean",
    label: "Clean",
    help: "Freshly compacted: one snapshot, right-sized files, no delete files.",
    factor: 1.0,
  },
  {
    id: "moderate",
    label: "Moderate",
    help: "~50 snapshots from incremental appends, some small files.",
    factor: 1.35,
  },
  {
    id: "messy",
    label: "Messy",
    help: "1000+ snapshots, many small files, positional & equality delete files, no compaction.",
    factor: 2.4,
  },
];

// speed: relative query execution cost (lower is faster)
// layout: how well-laid-out the files it writes are (lower is better)
export const ENGINES = [
  { id: "duckdb", label: "DuckDB", speed: 0.8, layout: 1.08 },
  { id: "spark", label: "Spark", speed: 1.5, layout: 0.95 },
  { id: "snowflake", label: "Snowflake", speed: 0.9, layout: 0.97 },
  { id: "trino", label: "Trino", speed: 1.15, layout: 1.0 },
  { id: "databricks", label: "Databricks", speed: 0.85, layout: 0.93 },
];

export const byId = (list, id) => list.find((x) => x.id === id);

// --- Synthetic results -----------------------------------------------------
// Deterministic so the same configuration always shows the same numbers.

function hash(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function rand(seed) {
  // mulberry32 single draw in [0, 1)
  let t = (seed + 0x6d2b79f5) | 0;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

export function getResults(cfg) {
  const ds = byId(DATASETS, cfg.dataset);
  const cat = byId(CATALOGS, cfg.catalog);
  const mess = byId(MESSINESS, cfg.messiness);
  const writer = byId(ENGINES, cfg.writeEngine);
  const reader = byId(ENGINES, cfg.readEngine);
  // sub-linear scaling in SF, as real engines show
  const sfScale = Math.pow(cfg.scaleFactor, 0.85);
  const key = [cfg.catalog, cfg.dataset, cfg.scaleFactor, cfg.messiness, cfg.writeEngine, cfg.readEngine].join("|");

  const rows = [];
  for (let q = 1; q <= ds.queries; q++) {
    // intrinsic query weight — the same for every configuration
    const base = 0.08 + Math.pow(rand(hash(`${cfg.dataset}-q${q}`)), 2.2) * 1.6;
    // per-engine affinity for this query (some engines love some queries)
    const affinity = 0.75 + rand(hash(`${cfg.readEngine}-${cfg.dataset}-q${q}`)) * 0.5;
    const noise = 0.95 + rand(hash(`${key}-q${q}`)) * 0.1;
    // planning cost: catalog round trips + manifest reads, grows with messiness
    const planning = (cat.latencyMs / 1000) * (2 + mess.factor * 3);
    const exec = base * sfScale * reader.speed * affinity * mess.factor * writer.layout;
    rows.push({ query: `Q${q}`, seconds: +(planning + exec * noise).toFixed(3) });
  }
  return rows;
}
