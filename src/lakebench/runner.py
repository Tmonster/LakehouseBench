"""Generate, load and run benchmarks."""

from __future__ import annotations

import datetime as dt
import importlib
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


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def generate(benchmark: str, scale_factor: float, data_root: Path, overwrite: bool = False) -> Path:
    """DuckDB generates every table of the benchmark as parquet (skipped if already present)."""
    from engines.duckdb.datagen import is_generated

    bench = get_benchmark(benchmark)
    out = data_dir(data_root, bench.name, scale_factor)
    if overwrite or not is_generated(out):
        log(f"generating {bench.name} sf={scale_factor:g} -> {out}")
        started = time.perf_counter()
        importlib.import_module(f"engines.duckdb.{bench.name}.load.generate").generate(scale_factor, out, overwrite=overwrite)
        log(f"generated {bench.name} sf={scale_factor:g} in {time.perf_counter() - started:.0f}s")
    return out


# --- load state ----------------------------------------------------------------
# Remember when each namespace finished loading, so runs can wait for background
# maintenance (catalog setting `settle_minutes`).

def load_state_path(state_root: Path, catalog: CatalogConfig, ns: str) -> Path:
    return Path(state_root) / catalog.name / "loads" / f"{ns}.json"


def read_load_state(state_root: Path, catalog: CatalogConfig, ns: str) -> dict | None:
    p = load_state_path(state_root, catalog, ns)
    return json.loads(p.read_text()) if p.exists() else None


def _write_load_state(state_root: Path, catalog: CatalogConfig, ns: str, state: dict) -> None:
    p = load_state_path(state_root, catalog, ns)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2))


def _apply_maintenance(catalog: CatalogConfig, ns: str, tables: list[str], quiet: bool = False) -> None:
    if catalog.type == "s3tables" and catalog.compaction:
        from lakebench import s3tables

        s3tables.set_compaction(catalog, ns, tables, enabled=catalog.compaction == "on")
        if not quiet:
            log(f"{ns}: S3 Tables compaction {catalog.compaction} for {len(tables)} tables")


def load(
    catalog: CatalogConfig,
    benchmark: str,
    scale_factor: float,
    write_engine: str,
    data_root: Path,
    replace: bool = False,
    engine=None,
    state_root: Path = Path("results"),
    engine_options: dict | None = None,
) -> str:
    """Create the benchmark's Iceberg tables in `catalog` with `write_engine`."""
    bench = get_benchmark(benchmark)
    src = generate(bench.name, scale_factor, data_root)
    ns = namespace(bench.name, scale_factor, write_engine)
    own = engine is None
    engine = engine or get_engine(write_engine, catalog, **(engine_options or {}))
    try:
        existing = set(engine.list_tables(ns))
        if existing and not replace:
            missing = set(bench.tables) - existing
            if not missing:
                log(f"{ns}: already loaded by {write_engine} (use --replace to reload)")
                # make sure the tables carry this catalog's maintenance settings
                _apply_maintenance(catalog, ns, list(bench.tables))
                if read_load_state(state_root, catalog, ns) is None:
                    # unknown load time: count from now so settle waits stay conservative
                    _write_load_state(state_root, catalog, ns, {"loaded_at": _now().isoformat(), "inferred": True})
                return ns
            raise RuntimeError(f"{ns} is partially loaded (missing {sorted(missing)}); rerun with --replace")
        for t in existing:
            engine.drop_table(ns, t)
        log(f"loading {ns} with {engine.version()}")
        if catalog.type == "s3tables" and catalog.compaction:
            engine.on_table_created = lambda n, t: _apply_maintenance(catalog, n, [t], quiet=True)
        started = time.perf_counter()
        engine.load(bench.name, ns, src)
        seconds = time.perf_counter() - started
        _apply_maintenance(catalog, ns, list(bench.tables))
        _write_load_state(state_root, catalog, ns, {
            "loaded_at": _now().isoformat(),
            "seconds": round(seconds, 1),
            "write_engine": write_engine,
            "write_engine_version": engine.version(),
            "compaction": catalog.compaction,
        })
        log(f"loaded {ns} in {seconds:.1f}s")
    finally:
        if own:
            engine.close()
    return ns


def wait_for_settle(catalog: CatalogConfig, scale_factor: float, ns: str, state_root: Path) -> float:
    """Sleep until `settle_minutes` have passed since `ns` was loaded. Returns seconds slept."""
    minutes = catalog.settle_minutes_for(scale_factor)
    if not minutes:
        return 0.0
    state = read_load_state(state_root, catalog, ns)
    loaded_at = dt.datetime.fromisoformat(state["loaded_at"]) if state else _now()
    remaining = (loaded_at + dt.timedelta(minutes=minutes) - _now()).total_seconds()
    if remaining > 0:
        log(f"{ns}: waiting {remaining / 60:.1f} min so {minutes:g} min have passed since loading")
        time.sleep(remaining)
        return remaining
    return 0.0


def table_snapshot(catalog: CatalogConfig, ns: str, tables: list[str]) -> dict:
    """Per-table metadata at benchmark time: snapshots, data files, bytes, and S3 Tables maintenance."""
    from engines.pyiceberg.catalog_connector import connect

    cat = connect(catalog)
    out: dict[str, dict] = {}
    for t in tables:
        tbl = cat.load_table((ns, t))
        snap = tbl.current_snapshot()
        summary = snap.summary if snap else None
        out[t] = {
            "snapshots": len(tbl.metadata.snapshots),
            "data_files": int(summary["total-data-files"]) if summary and "total-data-files" in summary else None,
            "bytes": int(summary["total-files-size"]) if summary and "total-files-size" in summary else None,
            "last_operation": summary.operation.value if summary else None,
        }
    if catalog.type == "s3tables":
        from lakebench import s3tables

        for t, m in s3tables.maintenance_status(catalog, ns, tables).items():
            out[t]["maintenance"] = m
    return out


# --- run -----------------------------------------------------------------------

@dataclass
class QueryResult:
    query: str
    status: str  # ok | error | timeout | crashed
    seconds: float | None = None  # median of the timed runs
    runs: list[float] = field(default_factory=list)
    rows: int | None = None
    error: str | None = None


def result_path(out_dir: Path, catalog: CatalogConfig, ns: str, read_engine: str) -> Path:
    return Path(out_dir) / catalog.name / f"{ns}__read-{read_engine}.json"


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
    resume: bool = False,
    wait: bool = True,
    engine_options: dict | None = None,
) -> Path:
    """Time every query with `read_engine` against tables written by `write_engine`.

    Each query runs `warmup` untimed times, then `repeat` timed times; the
    reported time is the median of the timed runs.  The report is rewritten
    after every query; with `resume`, queries already in it are skipped.
    """
    bench = get_benchmark(benchmark)
    ns = namespace(bench.name, scale_factor, write_engine)
    query_ids = queries or bench.query_ids()
    out = result_path(out_dir, catalog, ns, read_engine)
    out.parent.mkdir(parents=True, exist_ok=True)

    report: dict | None = None
    if resume and out.exists():
        report = json.loads(out.read_text())
        if report.get("complete"):
            log(f"{out} is complete; nothing to resume")
            return out
    done = {r["query"] for r in report["queries"]} if report else set()

    def save():
        report["total_seconds"] = round(sum(r["seconds"] or 0 for r in report["queries"]), 4)
        tmp = out.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, indent=2))
        tmp.replace(out)

    own = engine is None
    engine = engine or get_engine(read_engine, catalog, **(engine_options or {}))
    try:
        if set(bench.tables) - set(engine.list_tables(ns)):
            raise RuntimeError(f"{ns} is not loaded; run `lakebench load` with --write-engine {write_engine} first")
        waited = wait_for_settle(catalog, scale_factor, ns, out_dir) if wait and not report else 0.0
        if report is None:
            load_state = read_load_state(out_dir, catalog, ns)
            report = {
                "catalog": catalog.name,
                "catalog_type": catalog.type,
                "compaction": catalog.compaction,
                "benchmark": bench.name,
                "scale_factor": scale_factor,
                "messiness": "clean",
                "write_engine": write_engine,
                "read_engine": read_engine,
                "read_engine_version": engine.version(),
                "namespace": ns,
                "repeat": repeat,
                "warmup": warmup,
                "loaded_at": load_state and load_state.get("loaded_at"),
                "settle_minutes": catalog.settle_minutes_for(scale_factor),
                "waited_seconds": round(waited, 1),
                "started_at": _now().isoformat(timespec="seconds"),
                "host": {"machine": platform.machine(), "python": platform.python_version()},
                "tables": table_snapshot(catalog, ns, list(bench.tables)),
                "complete": False,
                "in_progress": None,
                "queries": [],
            }
            save()
        engine.use_namespace(ns)
        log(f"running {bench.name} sf={scale_factor:g} on {catalog.name}: written by {write_engine}, read by {engine.version()}")
        for q in query_ids:
            label = f"Q{q}"
            if label in done:
                continue
            report["in_progress"] = {"query": label, "started_at": _now().isoformat()}
            save()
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
            report["queries"].append(asdict(res))
            report["in_progress"] = None
            save()
        order = {f"Q{q}": i for i, q in enumerate(bench.query_ids())}
        report["queries"].sort(key=lambda r: order.get(r["query"], 10**6))
        report["complete"] = set(f"Q{q}" for q in query_ids) <= {r["query"] for r in report["queries"]}
        report["finished_at"] = _now().isoformat(timespec="seconds")
        save()
    finally:
        if own:
            engine.close()

    ok = sum(r["status"] == "ok" for r in report["queries"])
    log(f"{ok}/{len(report['queries'])} queries ok, total {report['total_seconds']:.2f}s -> {out}")
    return out
