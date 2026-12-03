"""Generate TPC-DS data with DuckDB (`dsdgen`) into one parquet file per table."""

from __future__ import annotations

from pathlib import Path

from lakebench.benchmarks import TPCDS

from ...datagen import generate as _generate


def generate(scale_factor: float, out_dir: Path, overwrite: bool = False) -> Path:
    return _generate(TPCDS, scale_factor, out_dir, overwrite=overwrite)
