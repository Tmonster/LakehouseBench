"""Generate benchmark data with DuckDB's tpch / tpcds extensions and write one parquet file per table."""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import duckdb

from lakebench.benchmarks import Benchmark

from .sql import exec_sql, ident, lit

MARKER = "_SUCCESS.json"

GENERATORS = {
    "tpch": ("tpch", "dbgen"),
    "tpcds": ("tpcds", "dsdgen"),
}


def is_generated(out_dir: Path) -> bool:
    return (out_dir / MARKER).exists()


def generate(benchmark: Benchmark, scale_factor: float, out_dir: Path, overwrite: bool = False) -> Path:
    """Write <out_dir>/<table>.parquet for every table of `benchmark` at `scale_factor`."""
    out_dir = Path(out_dir)
    if is_generated(out_dir) and not overwrite:
        return out_dir
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    extension, procedure = GENERATORS[benchmark.name]
    # Generate into an on-disk database so large scale factors can spill.
    db_path = out_dir / ".generate.duckdb"
    started = time.time()
    con = duckdb.connect(str(db_path))
    try:
        # leave room for everything else on the machine
        total_gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
        exec_sql(con, f"SET memory_limit = '{int(total_gb * 0.5)}GB'")
        exec_sql(con, f"SET temp_directory = {lit(out_dir / '.tmp')}")
        exec_sql(con, f"INSTALL {extension}")
        exec_sql(con, f"LOAD {extension}")
        exec_sql(con, f"CALL {procedure}(sf={scale_factor})")
        for table in benchmark.tables:
            target = out_dir / f"{table}.parquet"
            exec_sql(con, f"COPY {ident(table)} TO {lit(target)} (FORMAT parquet, COMPRESSION zstd)")
        rows = {t: exec_sql(con, f"SELECT count(*) FROM {ident(t)}")[0][0] for t in benchmark.tables}
    finally:
        con.close()
        db_path.unlink(missing_ok=True)
        shutil.rmtree(out_dir / ".tmp", ignore_errors=True)
        Path(str(db_path) + ".wal").unlink(missing_ok=True)

    (out_dir / MARKER).write_text(json.dumps({
        "benchmark": benchmark.name,
        "scale_factor": scale_factor,
        "generator": f"duckdb {duckdb.__version__} {procedure}",
        "seconds": round(time.time() - started, 2),
        "rows": rows,
    }, indent=2))
    return out_dir
