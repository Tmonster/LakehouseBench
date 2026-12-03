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

> **Status:** the benchmark harness below runs for real against Iceberg catalogs; the report page
> still shows synthetic numbers, which come from `getResults()` in
> `assets/data.js`. To plug in real runs, replace that function; the UI only
> depends on its return shape `[{ query: "Q1", seconds: 1.23 }, …]`.

## Running the benchmark

Prerequisites: Docker, Java 17+ (for Spark), and [uv](https://docs.astral.sh/uv/).

```sh
uv sync                                                      # Python 3.12 env with duckdb, pyspark, pyiceberg
docker compose -f docker/lakekeeper/docker-compose.yml up -d --wait   # local catalog (see below)

uv run lakebench generate -b tpch --sf 1                     # DuckDB writes data/tpch/sf1/<table>.parquet
uv run lakebench load -c local -b tpch --sf 1 -w spark       # Spark creates the Iceberg tables from it
uv run lakebench run  -c local -b tpch --sf 1 -w spark -r duckdb   # DuckDB times all 22 queries
```

`run` gives each query 1 untimed warm-up and 3 timed runs (`--warmup`, `--repeat`), and reports the median.
It writes `results/<catalog>/<benchmark>_sf<sf>_<writer>__read-<reader>.json`. That file holds one
`{query, seconds, runs, rows, status}` entry per query, which is the same shape the report page uses.
Use `-q 1,3,5-7` to run a subset of queries.

Each writer gets its own namespace (`tpch_sf1_spark`, `tpch_sf1_duckdb`, ...), so tables written by
different engines live side by side in one catalog. Any reader can then query any writer's tables.

### Verifying correctness

```sh
uv run lakebench verify -c local -b tpcds --sf 0.01
```

`verify` loads the benchmark with every engine, then has every engine read every engine's tables. It checks
the row count of every table and the result of every query against a reference: DuckDB running the same
SQL directly on the parquet files. Values must match to a relative tolerance of 1e-5, because Spark
computes `avg()` of decimals as `DECIMAL(19,6)` while DuckDB returns a double. Last verified on the local
Lakekeeper catalog: TPC-H SF 0.01 and SF 1, and TPC-DS SF 0.01. All 9 writer × reader pairs passed every
table and every query.

```sh
uv run pytest            # module checks + a DuckDB/PyIceberg round trip if the local catalog is up
```

### Local catalog

`docker/lakekeeper/docker-compose.yml` runs [Lakekeeper](https://github.com/lakekeeper/lakekeeper) with
Postgres and Silo, an S3-compatible MinIO fork. It uses host networking on ports 18181 (catalog),
19300/19301 (S3 / console) and 15432 (Postgres). The `lakebench` warehouse has STS turned on, so
engines get short-lived credentials from the catalog and need none of their own. Tear it down with
`docker compose -f docker/lakekeeper/docker-compose.yml down -v`.

### Catalogs

Catalogs are named in `catalogs.toml` and picked with `--catalog`. There are three types:

| type | covers | status |
|---|---|---|
| `rest` | Lakekeeper, Polaris, Nessie, Unity, Gravitino, ... (supports `auth = none / oauth2 / token`) | verified (Lakekeeper, auth `none`) |
| `s3tables` | AWS S3 Tables, through its Iceberg REST endpoint with SigV4 | written, **not yet run** |
| `glue` | AWS Glue Data Catalog, through its Iceberg REST endpoint with SigV4 | written, **not yet run** |

## Layout

```
index.html, assets/          the report page (GitHub Pages, deploy from branch main, /)
catalogs.toml                named catalog connections
docker/lakekeeper/           local catalog for development and verification
scripts/scaffold_engines.py  generates the per-query and load modules from DuckDB's TPC query text
src/lakebench/               CLI, runner (generate / load / run), cross-engine verify
src/engines/
  base.py                    the Engine interface
  <engine>/                  duckdb | spark | pyiceberg
    catalog_connector/       rest.py, s3tables.py, glue.py: connect the engine to a catalog
    create_table.py          create an Iceberg table from a parquet file
    write.py                 append a parquet file to an existing table
    read.py                  read a table into Arrow
    tpch/ tpcds/
      load/load.py           create every benchmark table from the generated parquet
      load/generate.py       (duckdb only) generate the parquet with dbgen / dsdgen
      queries/qNN.py         one module per query: SQL plus run(engine)
```

The query modules are plain Python and can be edited by hand. `scripts/scaffold_engines.py` writes them
from DuckDB's `tpch_queries()` / `tpcds_queries()`. It applies per-engine dialect fixes (Spark gets
backtick identifiers) and skips existing files unless you pass `--force`.

### Engine notes

- **DuckDB** uses the `iceberg` extension, with the catalog attached via `ATTACH ... (TYPE iceberg)`.
  DuckDB caches remote file data in memory by default. That is **turned off** here
  (`external_file_cache=False`) so repeated runs read from object storage, as Spark and PyIceberg do.
- **Spark** runs PySpark 4.1 in local mode with `iceberg-spark-runtime-4.1_2.13:1.11.0` and the
  `iceberg-aws-bundle`, both downloaded from Maven on first start. `spark.sql.shuffle.partitions`
  defaults to the CPU count.
- **PyIceberg** has no SQL engine. A PyIceberg query scans each table it uses through PyIceberg, reading
  only the columns listed in the module's `TABLES`, into Arrow. It then runs the SQL with an in-memory
  DuckDB over those Arrow tables. Its timings therefore measure PyIceberg's planning and IO, plus DuckDB
  compute on in-memory data. Row filters are not pushed down yet. PyIceberg loads data in batches
  of 5M rows inside a single transaction.

### Not implemented yet

- Metadata messiness. Every load is "clean" (one snapshot per table). `write.py` (append) is the building
  block for the moderate and messy levels.
- Feeding `results/` into the report page. The page still shows synthetic numbers.

## Run locally

```sh
python3 -m http.server 8000   # then open http://localhost:8000
```

ES modules need to be served over HTTP. Opening the file directly with `file://` won't work.
