# catalogbench

A benchmark for open table formats (Iceberg) across lakehouse catalogs.

The report page lets you configure comparison **columns**. Each one has:

| Knob | Options |
|---|---|
| Catalog | AWS S3 Tables, AWS Glue, Unity Catalog, Apache Polaris, Lakekeeper, Project Nessie |
| Benchmark | TPC-H, TPC-DS (shared by all columns, set on the baseline) |
| ↳ Scale factor | 1, 10, 100, 1000 |
| ↳ Metadata messiness | Clean, Moderate, Messy |
| Write engine | DuckDB, Spark, Snowflake, Trino, Databricks |
| Read engine | DuckDB, Spark, Snowflake, Trino, Databricks |

The first column is the baseline. You can have up to 8 columns, and each new one starts as a copy of the last.
The page shows summary tiles, a per-query chart (in seconds or relative to the baseline) and a
per-query results table. The configuration is stored in the URL, so a link reproduces the comparison.

> **Status:** preview. The numbers are synthetic and come from `getResults()` in
> `assets/data.js`. To plug in real runs, replace that function; the UI only
> depends on its return shape `[{ query: "Q1", seconds: 1.23 }, …]`.

## Layout

```
index.html            the report page (static, no build step)
assets/data.js        knob definitions + result source (currently synthetic)
assets/app.js         state, URL sync, config cards, tiles, chart, table, CSV export
assets/style.css
.nojekyll             serve files as-is (GitHub Pages: deploy from branch main, /)
```

## Run locally

```sh
python3 -m http.server 8000   # then open http://localhost:8000
```

ES modules need to be served over HTTP. Opening the file directly with `file://` won't work.
