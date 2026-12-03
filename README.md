# catalogbench

A benchmark for open table formats (Iceberg) across lakehouse catalogs.

The report page lets you configure comparison **columns**. Each one has:

| Knob | Options |
|---|---|
| Catalog *(per column)* | AWS S3 Tables, AWS Glue, Unity Catalog, Apache Polaris, Lakekeeper, Project Nessie |
| Read engine *(per column)* | DuckDB, Spark, Snowflake, Trino, Databricks |
| Benchmark *(baseline only)* | TPC-H, TPC-DS |
| ↳ Scale factor *(baseline only)* | 1, 10, 100, 1000 |
| ↳ Metadata messiness *(baseline only)* | Clean, Moderate, Messy |
| Write engine *(baseline only)* | DuckDB, Spark, Snowflake, Trino, Databricks |

The baseline-only knobs are set on the first column and locked for every other column, so every column reads the same data and only the catalog and read engine change.

You can have up to 8 columns, and each new one starts as a copy of the last.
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
