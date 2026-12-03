"""Load TPC-DS into Iceberg with PyIceberg, from the parquet files DuckDB generated."""

from __future__ import annotations

from pathlib import Path

from lakebench.benchmarks import TPCDS


def load(engine, namespace: str, data_dir: Path) -> None:
    engine.create_namespace(namespace)
    for table in TPCDS.tables:
        engine.create_table(namespace, table, Path(data_dir) / f"{table}.parquet")
