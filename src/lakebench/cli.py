"""lakebench command line.

    lakebench generate --benchmark tpch --sf 1
    lakebench load     --catalog local --benchmark tpch --sf 1 --write-engine spark
    lakebench run      --catalog local --benchmark tpch --sf 1 --write-engine spark --read-engine duckdb
    lakebench verify   --catalog local --benchmark tpch --sf 0.01
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from engines import ENGINES
from lakebench.benchmarks import BENCHMARKS
from lakebench.config import DEFAULT_CONFIG, load_catalog_config


def _queries(spec: str | None) -> list[int] | None:
    """'1,3,5-7' -> [1, 3, 5, 6, 7]"""
    if not spec:
        return None
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out.extend(range(int(a), int(b or a) + 1))
    return out


def _options(pairs: list[str] | None) -> dict:
    """['driver_memory=32g', 'threads=16'] -> {'driver_memory': '32g', 'threads': 16}"""
    out = {}
    for pair in pairs or []:
        k, sep, v = pair.partition("=")
        if not sep:
            raise SystemExit(f"--engine-opt expects key=value, got {pair!r}")
        out[k.strip()] = int(v) if v.strip().isdigit() else v.strip()
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lakebench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, catalog=True):
        p.add_argument("--benchmark", "-b", choices=sorted(BENCHMARKS), required=True)
        p.add_argument("--sf", type=float, default=1, help="scale factor (default 1)")
        p.add_argument("--data-dir", type=Path, default=Path("data"), help="where generated parquet lives (default ./data)")
        if catalog:
            p.add_argument("--catalog", "-c", required=True, help="catalog name from catalogs.toml")
            p.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="catalog config file (default ./catalogs.toml)")

    p = sub.add_parser("generate", help="generate benchmark data as parquet with DuckDB")
    common(p, catalog=False)
    p.add_argument("--overwrite", action="store_true")

    p = sub.add_parser("load", help="create the benchmark's Iceberg tables with a write engine")
    common(p)
    p.add_argument("--write-engine", "-w", choices=sorted(ENGINES), required=True)
    p.add_argument("--replace", action="store_true", help="drop and recreate existing tables")
    p.add_argument("--engine-opt", "-o", action="append", help="engine option key=value (repeatable)")
    p.add_argument("--state", type=Path, default=Path("results"), help="where load times are recorded")

    p = sub.add_parser("run", help="time the benchmark queries with a read engine")
    common(p)
    p.add_argument("--write-engine", "-w", choices=sorted(ENGINES), required=True)
    p.add_argument("--read-engine", "-r", choices=sorted(ENGINES), required=True)
    p.add_argument("--queries", "-q", help="subset, e.g. 1,3,5-7 (default: all)")
    p.add_argument("--repeat", type=int, default=3, help="timed runs per query (median is reported)")
    p.add_argument("--warmup", type=int, default=1, help="untimed runs per query first")
    p.add_argument("--out", type=Path, default=Path("results"))
    p.add_argument("--resume", action="store_true", help="continue an unfinished report, skipping recorded queries")
    p.add_argument("--no-wait", action="store_true", help="ignore the catalog's settle_minutes")
    p.add_argument("--engine-opt", "-o", action="append", help="engine option key=value (repeatable)")

    p = sub.add_parser("verify", help="load with every engine, read with every engine, and check results")
    common(p)
    p.add_argument("--engines", default=",".join(ENGINES), help=f"comma list (default {','.join(ENGINES)})")
    p.add_argument("--queries", "-q", help="subset, e.g. 1,3,5-7 (default: all)")
    p.add_argument("--replace", action="store_true", help="reload tables even if present")
    p.add_argument("--report", type=Path, help="write the verification matrix as JSON")

    p = sub.add_parser("matrix", help="load and run every catalog x benchmark x sf x writer x reader combination")
    p.add_argument("--catalogs", required=True, help="comma list of catalog names")
    p.add_argument("--benchmarks", default="tpch,tpcds")
    p.add_argument("--sf", default="10,100", help="comma list of scale factors")
    p.add_argument("--engines", default=",".join(ENGINES))
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--warmup", type=int, default=0)
    p.add_argument("--data-dir", type=Path, default=Path("data"))
    p.add_argument("--out", type=Path, default=Path("results"))
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--memory-max", default="30G", help="memory cap per subprocess ('' to disable)")
    p.add_argument("--query-timeout", type=float, help="seconds per query (default 600 at sf<=10, else 1800)")

    args = ap.parse_args(argv)

    if args.cmd == "matrix":
        from lakebench.matrix import MatrixConfig, run_matrix

        split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
        totals = run_matrix(MatrixConfig(
            catalogs=split(args.catalogs), benchmarks=split(args.benchmarks),
            scale_factors=[float(x) for x in split(args.sf)], engines=split(args.engines),
            repeat=args.repeat, warmup=args.warmup, data_dir=args.data_dir, out_dir=args.out,
            config=args.config, memory_max=args.memory_max or None, query_timeout=args.query_timeout,
        ))
        return 0 if not totals["failed"] else 1

    from lakebench import runner

    if args.cmd == "generate":
        runner.generate(args.benchmark, args.sf, args.data_dir, overwrite=args.overwrite)
        return 0

    catalog = load_catalog_config(args.catalog, args.config)
    if args.cmd == "load":
        runner.load(catalog, args.benchmark, args.sf, args.write_engine, args.data_dir, replace=args.replace,
                    state_root=args.state, engine_options=_options(args.engine_opt))
    elif args.cmd == "run":
        runner.run(catalog, args.benchmark, args.sf, args.write_engine, args.read_engine,
                   queries=_queries(args.queries), repeat=args.repeat, warmup=args.warmup, out_dir=args.out,
                   resume=args.resume, wait=not args.no_wait, engine_options=_options(args.engine_opt))
    elif args.cmd == "verify":
        from lakebench.verify import verify

        engines = [e.strip() for e in args.engines.split(",") if e.strip()]
        unknown = set(engines) - set(ENGINES)
        if unknown:
            ap.error(f"unknown engines: {', '.join(sorted(unknown))}")
        ok = verify(catalog, args.benchmark, args.sf, engines, args.data_dir,
                    queries=_queries(args.queries), replace=args.replace, report_path=args.report)
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
