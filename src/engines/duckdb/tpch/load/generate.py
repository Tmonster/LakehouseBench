"""Generate TPC-H data with DuckDB (`dbgen`) into one parquet file per table."""

from __future__ import annotations

from pathlib import Path

from lakebench.benchmarks import TPCH

from ...datagen import generate as _generate


def generate(scale_factor: float, out_dir: Path, overwrite: bool = False) -> Path:
    return _generate(TPCH, scale_factor, out_dir, overwrite=overwrite)
