"""Benchmark definitions shared by every engine."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Benchmark:
    name: str
    tables: tuple[str, ...]
    num_queries: int

    def query_ids(self) -> list[int]:
        return list(range(1, self.num_queries + 1))


TPCH = Benchmark(
    name="tpch",
    tables=("region", "nation", "supplier", "customer", "part", "partsupp", "orders", "lineitem"),
    num_queries=22,
)

TPCDS = Benchmark(
    name="tpcds",
    tables=(
        "call_center", "catalog_page", "catalog_returns", "catalog_sales", "customer",
        "customer_address", "customer_demographics", "date_dim", "household_demographics",
        "income_band", "inventory", "item", "promotion", "reason", "ship_mode", "store",
        "store_returns", "store_sales", "time_dim", "warehouse", "web_page", "web_returns",
        "web_sales", "web_site",
    ),
    num_queries=99,
)

BENCHMARKS = {b.name: b for b in (TPCH, TPCDS)}


def get_benchmark(name: str) -> Benchmark:
    try:
        return BENCHMARKS[name]
    except KeyError:
        raise ValueError(f"unknown benchmark {name!r}; choose from {', '.join(BENCHMARKS)}") from None


def sf_label(scale_factor: float) -> str:
    """0.01 -> '0_01', 10 -> '10' (safe for namespaces and paths)."""
    s = f"{scale_factor:g}"
    return s.replace(".", "_")


def namespace(benchmark: str, scale_factor: float, write_engine: str) -> str:
    """Each (benchmark, scale factor, writer) gets its own namespace so writers never collide."""
    return f"{benchmark}_sf{sf_label(scale_factor)}_{write_engine}"


def data_dir(root: Path, benchmark: str, scale_factor: float) -> Path:
    """Where DuckDB writes the generated parquet files: <root>/<benchmark>/sf<sf>/<table>.parquet"""
    return root / benchmark / f"sf{sf_label(scale_factor)}"
