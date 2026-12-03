"""Cross-engine correctness check.

Every engine loads the benchmark into the catalog, then every engine reads
every engine's tables and runs every query.  Each result is compared with a
reference: DuckDB running the same SQL directly on the generated parquet
files, with no catalog or table format in between.
"""

from __future__ import annotations

import datetime as dt
import importlib
import json
import math
import re
import time
from decimal import Decimal
from pathlib import Path

import duckdb

from engines import get_engine
from lakebench import runner
from lakebench.benchmarks import data_dir, get_benchmark, namespace
from lakebench.config import CatalogConfig

log = runner.log
_first_line = runner._first_line
# Engines legitimately differ in the last digits: e.g. Spark computes avg() of a
# DECIMAL(15,2) as DECIMAL(19,6) while DuckDB returns a double.
REL_TOL = 1e-5
ABS_TOL = 1e-6


def _norm_value(v):
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (int, float, Decimal)):
        return float(v)
    if isinstance(v, str):
        return v.rstrip()  # CHAR(n) padding differs between engines
    if isinstance(v, (dt.date, dt.datetime, dt.time)):
        return v.isoformat()
    return v


def normalize(rows) -> list[tuple]:
    return [tuple(_norm_value(v) for v in row) for row in rows]


def _value_eq(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=ABS_TOL) or (math.isnan(a) and math.isnan(b))
    return a == b


def _rows_eq(a: tuple, b: tuple) -> bool:
    return len(a) == len(b) and all(_value_eq(x, y) for x, y in zip(a, b))


def _sort_key(row: tuple) -> str:
    # coarse rounding so rows that are equal within tolerance sort together
    return repr(tuple(float(f"{v:.4g}") if isinstance(v, float) else v for v in row))


def compare(expected: list[tuple], actual: list[tuple], sql: str) -> str:
    """'ok', 'ok-unordered' (same rows, tie order differs), or a mismatch description."""
    if len(expected) != len(actual):
        return f"row count {len(actual)} != expected {len(expected)}"
    if all(_rows_eq(e, a) for e, a in zip(expected, actual)):
        return "ok"
    se, sa = sorted(expected, key=_sort_key), sorted(actual, key=_sort_key)
    for i, (e, a) in enumerate(zip(se, sa)):
        if not _rows_eq(e, a):
            hint = " (ORDER BY ... LIMIT with ties?)" if re.search(r"\blimit\b", sql, re.I) else ""
            return f"first differing row {i}: got {a!r}, expected {e!r}{hint}"
    return "ok-unordered"


def reference_results(bench, src: Path, query_ids: list[int]) -> dict[int, list[tuple]]:
    con = duckdb.connect()
    for t in bench.tables:
        con.execute(f"CREATE VIEW \"{t}\" AS SELECT * FROM read_parquet('{(src / f'{t}.parquet').resolve()}')").fetchall()
    out = {}
    for q in query_ids:
        sql = importlib.import_module(f"engines.duckdb.{bench.name}.queries.q{q:02d}").SQL
        out[q] = normalize(con.execute(sql).fetchall())
    con.close()
    return out


def verify(
    catalog: CatalogConfig,
    benchmark: str,
    scale_factor: float,
    engines: list[str],
    data_root: Path,
    queries: list[int] | None = None,
    replace: bool = False,
    report_path: Path | None = None,
) -> bool:
    bench = get_benchmark(benchmark)
    query_ids = queries or bench.query_ids()
    src = runner.generate(bench.name, scale_factor, data_root)
    expected_rows = json.loads((src / "_SUCCESS.json").read_text())["rows"]

    log("computing reference results with DuckDB on raw parquet")
    reference = reference_results(bench, src, query_ids)

    instances = {}
    failures: list[str] = []
    matrix: dict[str, dict[str, dict]] = {}
    try:
        for name in engines:
            instances[name] = get_engine(name, catalog)
        for writer in engines:
            runner.load(catalog, bench.name, scale_factor, writer, data_root, replace=replace, engine=instances[writer])

        for reader in engines:
            eng = instances[reader]
            matrix[reader] = {}
            for writer in engines:
                ns = namespace(bench.name, scale_factor, writer)
                cell = {"tables_ok": 0, "queries_ok": 0, "unordered": 0, "seconds": 0.0, "problems": []}
                for t in bench.tables:
                    n = eng.read(ns, t).num_rows
                    if n == expected_rows[t]:
                        cell["tables_ok"] += 1
                    else:
                        cell["problems"].append(f"table {t}: {n} rows, expected {expected_rows[t]}")
                eng.use_namespace(ns)
                for q in query_ids:
                    sql = eng.query_module(bench.name, q).SQL
                    t0 = time.perf_counter()
                    try:
                        got = normalize(eng.run_query(bench.name, q))
                        verdict = compare(reference[q], got, sql)
                    except Exception as e:
                        verdict = f"error {type(e).__name__}: {_first_line(e)[:300]}"
                    cell["seconds"] += time.perf_counter() - t0
                    if verdict.startswith("ok"):
                        cell["queries_ok"] += 1
                        cell["unordered"] += verdict == "ok-unordered"
                    else:
                        cell["problems"].append(f"Q{q}: {verdict}")
                cell["seconds"] = round(cell["seconds"], 2)
                matrix[reader][writer] = cell
                status = "OK " if not cell["problems"] else "FAIL"
                log(f"{status} read={reader:<9} write={writer:<9} tables {cell['tables_ok']}/{len(bench.tables)}  "
                    f"queries {cell['queries_ok']}/{len(query_ids)}  ({cell['seconds']:.1f}s)")
                for p in cell["problems"]:
                    log(f"       {p}")
                    failures.append(f"read={reader} write={writer} {p}")
    finally:
        for eng in instances.values():
            eng.close()

    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps({
            "catalog": catalog.name, "benchmark": bench.name, "scale_factor": scale_factor,
            "engines": engines, "queries": len(query_ids), "matrix": matrix,
        }, indent=2))
        log(f"report -> {report_path}")

    log("ALL CHECKS PASSED" if not failures else f"{len(failures)} problem(s)")
    return not failures
