"""The interface every engine implements.

Each engine lives in its own package with the same layout:

    engines/<engine>/
        catalog_connector/<catalog type>.py   connect to a catalog (rest, s3tables, glue)
        create_table.py                       create an Iceberg table from a parquet file
        write.py                              append a parquet file to an existing table
        read.py                               read a table back
        <benchmark>/load/load.py              load every benchmark table from parquet
        <benchmark>/queries/qNN.py            one module per query, exposing run()
"""

from __future__ import annotations

import importlib
from abc import ABC, abstractmethod
from pathlib import Path
from types import ModuleType
from typing import Any

import pyarrow as pa

from lakebench.config import CatalogConfig

# Name every engine gives the attached catalog in its own SQL namespace.
CATALOG_ALIAS = "cat"


class Engine(ABC):
    name: str

    def __init__(self, catalog: CatalogConfig):
        self.catalog = catalog

    # --- catalog / table operations -------------------------------------
    @abstractmethod
    def create_namespace(self, namespace: str) -> None: ...

    @abstractmethod
    def list_tables(self, namespace: str) -> list[str]: ...

    @abstractmethod
    def drop_table(self, namespace: str, table: str) -> None: ...

    @abstractmethod
    def create_table(self, namespace: str, table: str, parquet: Path) -> None: ...

    @abstractmethod
    def write(self, namespace: str, table: str, parquet: Path) -> None: ...

    @abstractmethod
    def read(self, namespace: str, table: str, limit: int | None = None) -> pa.Table: ...

    # --- queries ----------------------------------------------------------
    @abstractmethod
    def use_namespace(self, namespace: str) -> None:
        """Make unqualified table names in queries resolve to this namespace."""

    def query_module(self, benchmark: str, query_id: int) -> ModuleType:
        return importlib.import_module(f"engines.{self.name}.{benchmark}.queries.q{query_id:02d}")

    def run_query(self, benchmark: str, query_id: int) -> list[tuple[Any, ...]]:
        """Execute one benchmark query and return all result rows as tuples."""
        rows = self.query_module(benchmark, query_id).run(self)
        return [tuple(r) for r in rows]

    def load(self, benchmark: str, namespace: str, data_dir: Path) -> None:
        module = importlib.import_module(f"engines.{self.name}.{benchmark}.load.load")
        module.load(self, namespace, data_dir)

    # --- lifecycle --------------------------------------------------------
    @abstractmethod
    def version(self) -> str: ...

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
