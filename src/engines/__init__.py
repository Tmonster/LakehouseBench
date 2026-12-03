"""Engine registry.

Engines are imported lazily so that, for example, running DuckDB does not
start a JVM for Spark.
"""

from __future__ import annotations

import importlib

from lakebench.config import CatalogConfig

ENGINES = {
    "duckdb": "engines.duckdb:DuckDBEngine",
    "spark": "engines.spark:SparkEngine",
    "pyiceberg": "engines.pyiceberg:PyIcebergEngine",
}


def get_engine(name: str, catalog: CatalogConfig, **options):
    try:
        path = ENGINES[name]
    except KeyError:
        raise ValueError(f"unknown engine {name!r}; choose from {', '.join(ENGINES)}") from None
    module, cls = path.split(":")
    return getattr(importlib.import_module(module), cls)(catalog, **options)
