"""Generate, load and run benchmarks."""

from __future__ import annotations

import datetime as dt
import json
import platform
import statistics
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path

from engines import get_engine
from lakebench.benchmarks import data_dir, get_benchmark, namespace
from lakebench.config import CatalogConfig


def _first_line(e: BaseException) -> str:
    return next((l.strip() for l in str(e).splitlines() if l.strip()), "")


def log(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def generate(benchmark: str, scale_factor: float, data_root: Path, overwrite: bool = False) -> Path:
    """DuckDB generates every table of the benchmark as parquet (skipped if already present)."""
    import importlib

    bench = get_benchmark(benchmark)
    out = data_dir(data_root, bench.name, scale_factor)
    gen = importlib.import_module(f"engines.duckdb.{bench.name}.load.generate")
    from engines.duckdb.datagen import is_generated

    if overwrite or not is_generated(out):
        log(f"generating {bench.name} sf={scale_factor:g} -> {out}")
        gen.generate(scale_factor, out, overwrite=overwrite)
    return out


def load(
    catalog: CatalogConfig,
    benchmark: str,
    scale_factor: float,
    write_engine: str,
    data_root: Path,
    replace: bool = False,
    engine=None,
) -> str:
    """Create the benchmark's Iceberg tables in `catalog` with `write_engine`."""
    bench = get_benchmark(benchmark)
    src = generate(bench.name, scale_factor, data_root)
    ns = namespace(bench.name, scale_factor, write_engine)
    own = engine is None
    engine = engine or get_engine(write_engine, catalog)
    try:
        existing = set(engine.list_tables(ns))
        if existing and not replace:
            missing = set(bench.tables) - existing
            if not missing:
                log(f"{ns}: already loaded by {write_engine} (use --replace to reload)")
                return ns
            raise RuntimeError(f"{ns} is partially loaded (missing {sorted(missing)}); rerun with --replace")
        for t in existing:
            engine.drop_table(ns, t)
        log(f"loading {ns} with {engine.version()}")
        started = time.perf_counter()
        engine.load(bench.name, ns, src)
        log(f"loaded {ns} in {time.perf_counter() - started:.1f}s")
    finally:
        if own:
            engine.close()
    return ns


@dataclass
class QueryResult:
    query: str
    status: str  # ok | error
    seconds: float | None = None  # median of the timed runs
    runs: list[float] = field(default_factory=list)
    rows: int | None = None
    error: str | None = None


def run(
    catalog: CatalogConfig,
    benchmark: str,
    scale_factor: float,
    write_engine: str,
    read_engine: str,
    queries: list[int] | None = None,
    repeat: int = 3,
    warmup: int = 1,
    out_dir: Path = Path("results"),
    engine=None,
) -> Path:
    """Time every query with `read_engine` against tables written by `write_engine`.

    Each query runs `warmup` untimed times, then `repeat` timed times; the
    reported time is the median of the timed runs.
    """
    bench = get_benchmark(benchmark)
    ns = namespace(bench.name, scale_factor, write_engine)
    query_ids = queries or bench.query_ids()
    own = engine is None
    engine = engine or get_engine(read_engine, catalog)
    results: list[QueryResult] = []
    started_at = dt.datetime.now(dt.timezone.utc)
    try:
        if set(bench.tables) - set(engine.list_tables(ns)):
            raise RuntimeError(f"{ns} is not loaded; run `lakebench load` with --write-engine {write_engine} first")
        engine.use_namespace(ns)
        log(f"running {bench.name} sf={scale_factor:g} on {catalog.name}: written by {write_engine}, read by {engine.version()}")
        for q in query_ids:
            label = f"Q{q}"
            try:
                for _ in range(warmup):
                    engine.run_query(bench.name, q)
                times, rows = [], 0
                for _ in range(repeat):
                    t0 = time.perf_counter()
                    rows = len(engine.run_query(bench.name, q))
                    times.append(time.perf_counter() - t0)
                res = QueryResult(label, "ok", round(statistics.median(times), 4), [round(t, 4) for t in times], rows)
                log(f"  {label:>4}  {res.seconds:8.3f}s  ({rows} rows)")
            except Exception as e:  # keep going; record the failure
                res = QueryResult(label, "error", error=f"{type(e).__name__}: {_first_line(e)}"[:500])
                log(f"  {label:>4}  ERROR {res.error}")
                traceback.print_exc(limit=1)
            results.append(res)
        version = engine.version()
    finally:
        if own:
            engine.close()

    report = {
        "catalog": catalog.name,
        "catalog_type": catalog.type,
        "benchmark": bench.name,
        "scale_factor": scale_factor,
        "messiness": "clean",
        "write_engine": write_engine,
        "read_engine": read_engine,
        "read_engine_version": version,
        "namespace": ns,
        "repeat": repeat,
        "warmup": warmup,
        "started_at": started_at.isoformat(timespec="seconds"),
        "host": {"machine": platform.machine(), "python": platform.python_version()},
        "total_seconds": round(sum(r.seconds or 0 for r in results), 4),
        "queries": [asdict(r) for r in results],
    }
    out = Path(out_dir) / catalog.name / f"{ns}__read-{read_engine}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    ok = sum(r.status == "ok" for r in results)
    log(f"{ok}/{len(results)} queries ok, total {report['total_seconds']:.2f}s -> {out}")
    return out
