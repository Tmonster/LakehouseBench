"""Run every combination of catalog x benchmark x scale factor x writer x reader.

Each load and each run happens in its own subprocess (optionally inside a
systemd scope with a memory cap), so an engine that runs out of memory or
hangs only loses the query it was on:

  * a query running longer than the timeout is killed and recorded as `timeout`
  * a process that dies mid-query is recorded as `crashed` (usually OOM)
  * either way the run is resumed from the next query

Re-running the same command skips finished work, so it can be interrupted.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from lakebench.benchmarks import namespace
from lakebench.config import load_catalog_config
from lakebench.runner import log, result_path


@dataclass
class MatrixConfig:
    catalogs: list[str]
    benchmarks: list[str]
    scale_factors: list[float]
    engines: list[str]
    repeat: int = 1
    warmup: int = 0
    data_dir: Path = Path("data")
    out_dir: Path = Path("results")
    config: Path = Path("catalogs.toml")
    memory_max: str | None = "30G"
    query_timeout: float | None = None  # seconds; None = by scale factor
    engine_options: dict[str, dict] | None = None

    def timeout_for(self, sf: float) -> float:
        if self.query_timeout:
            return self.query_timeout
        return 600 if sf <= 10 else 1800


DEFAULT_ENGINE_OPTIONS = {
    "spark": {"driver_memory": "22g"},
    "duckdb": {"memory_limit": "22GB"},
    "pyiceberg": {},
}


def _cli(*args: str) -> list[str]:
    return [sys.executable, "-m", "lakebench.cli", *args]


def _capped(cmd: list[str], memory_max: str | None) -> list[str]:
    if memory_max and shutil.which("systemd-run"):
        return ["systemd-run", "--user", "--scope", "--quiet",
                "-p", f"MemoryMax={memory_max}", "-p", "MemorySwapMax=0", "--", *cmd]
    return cmd


def _opts(cfg: MatrixConfig, engine: str) -> list[str]:
    opts = (cfg.engine_options or DEFAULT_ENGINE_OPTIONS).get(engine, {})
    return [x for k, v in opts.items() for x in ("-o", f"{k}={v}")]


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _mark(path: Path, query: str, status: str, error: str) -> None:
    """Record a query the subprocess could not record itself."""
    report = _read(path)
    if report is None:
        return
    if not any(r["query"] == query for r in report["queries"]):
        report["queries"].append({"query": query, "status": status, "seconds": None, "runs": [], "rows": None, "error": error})
    report["in_progress"] = None
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, indent=2))
    tmp.replace(path)


def _kill(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def _step(cmd: list[str], log_file: Path, memory_max: str | None) -> int:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with open(log_file, "a") as f:
        f.write(f"\n===== {dt.datetime.now().isoformat(timespec='seconds')} {' '.join(cmd)}\n")
        f.flush()
        return subprocess.run(_capped(cmd, memory_max), stdout=f, stderr=subprocess.STDOUT, start_new_session=True).returncode


def supervised_run(cmd: list[str], report: Path, timeout: float, log_file: Path, memory_max: str | None,
                   max_failures: int = 3) -> str:
    """Run `cmd` (a `lakebench run --resume ...`) until its report is complete."""
    failures = 0
    while True:
        with open(log_file, "a") as f:
            f.write(f"\n===== {dt.datetime.now().isoformat(timespec='seconds')} {' '.join(cmd)}\n")
            f.flush()
            proc = subprocess.Popen(_capped(cmd, memory_max), stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
            timed_out = None
            while proc.poll() is None:
                time.sleep(5)
                state = _read(report)
                ip = state and state.get("in_progress")
                if ip:
                    started = dt.datetime.fromisoformat(ip["started_at"])
                    if (dt.datetime.now(dt.timezone.utc) - started).total_seconds() > timeout:
                        timed_out = ip["query"]
                        _kill(proc)
            rc = proc.returncode
        state = _read(report)
        if state and state.get("complete"):
            return "complete"
        if timed_out:
            log(f"    {timed_out} timed out after {timeout:.0f}s; resuming")
            _mark(report, timed_out, "timeout", f"exceeded {timeout:.0f}s")
            continue
        ip = state and state.get("in_progress")
        if ip:
            log(f"    {ip['query']} crashed the process (exit {rc}, likely out of memory); resuming")
            _mark(report, ip["query"], "crashed", f"process exited with code {rc} (likely out of memory)")
            continue
        failures += 1
        log(f"    run exited with code {rc} outside a query ({failures}/{max_failures}); see {log_file}")
        if failures >= max_failures:
            return "failed"


def run_matrix(cfg: MatrixConfig) -> dict[str, int]:
    logs = cfg.out_dir / "logs"
    totals = {"complete": 0, "failed": 0, "skipped": 0}
    common = ["--config", str(cfg.config), "--data-dir", str(cfg.data_dir)]
    for sf in cfg.scale_factors:
        for bench in cfg.benchmarks:
            log(f"=== {bench} sf={sf:g}")
            if _step(_cli("generate", "-b", bench, "--sf", f"{sf:g}", "--data-dir", str(cfg.data_dir)),
                     logs / f"generate_{bench}_sf{sf:g}.log", None) != 0:
                log(f"generate failed; skipping {bench} sf={sf:g}")
                totals["failed"] += len(cfg.catalogs) * len(cfg.engines) ** 2
                continue

            loaded: dict[tuple[str, str], bool] = {}
            for cat in cfg.catalogs:
                for writer in cfg.engines:
                    ns = namespace(bench, sf, writer)
                    log(f"load   {cat:<26} {ns}")
                    rc = _step(_cli("load", "-c", cat, "-b", bench, "--sf", f"{sf:g}", "-w", writer,
                                    "--state", str(cfg.out_dir), *common, *_opts(cfg, writer)),
                               logs / cat / f"load_{ns}.log", cfg.memory_max)
                    loaded[(cat, writer)] = rc == 0
                    if rc != 0:
                        log(f"       load failed (exit {rc}); see {logs / cat / f'load_{ns}.log'}")

            # interleave catalogs per (writer, reader) so both see similar machine conditions
            for writer in cfg.engines:
                for reader in cfg.engines:
                    for cat in cfg.catalogs:
                        ns = namespace(bench, sf, writer)
                        if not loaded[(cat, writer)]:
                            totals["skipped"] += 1
                            continue
                        catalog = load_catalog_config(cat, cfg.config)
                        report = result_path(cfg.out_dir, catalog, ns, reader)
                        if (_read(report) or {}).get("complete"):
                            totals["complete"] += 1
                            continue
                        log(f"run    {cat:<26} {ns} read by {reader}")
                        cmd = _cli("run", "-c", cat, "-b", bench, "--sf", f"{sf:g}", "-w", writer, "-r", reader,
                                   "--repeat", str(cfg.repeat), "--warmup", str(cfg.warmup), "--resume",
                                   "--out", str(cfg.out_dir), *common, *_opts(cfg, reader))
                        status = supervised_run(cmd, report, cfg.timeout_for(sf),
                                                logs / cat / f"run_{ns}__read-{reader}.log", cfg.memory_max)
                        state = _read(report) or {"queries": []}
                        ok = sum(r["status"] == "ok" for r in state["queries"])
                        log(f"       {status}: {ok}/{len(state['queries'])} ok, {state.get('total_seconds', 0):.1f}s")
                        totals[status] += 1
    log(f"matrix done: {totals}")
    return totals
