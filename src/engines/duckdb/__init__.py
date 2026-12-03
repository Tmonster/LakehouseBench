"""DuckDB engine: reads and writes Iceberg through DuckDB's `iceberg` extension."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pyarrow as pa

from engines.base import CATALOG_ALIAS, Engine
from lakebench.config import CatalogConfig

from . import create_table, read, write
from .catalog_connector import attach
from .sql import exec_sql, ident

EXTENSIONS = ("httpfs", "iceberg")


class DuckDBEngine(Engine):
    name = "duckdb"

    def __init__(
        self,
        catalog: CatalogConfig,
        threads: int | None = None,
        memory_limit: str | None = None,
        external_file_cache: bool = False,
    ):
        super().__init__(catalog)
        self.con = duckdb.connect()
        # DuckDB caches remote file data in memory by default, so repeated runs
        # would read from RAM instead of object storage.  Spark and PyIceberg do
        # not, so it is off unless explicitly requested.
        exec_sql(self.con, f"SET enable_external_file_cache = {str(external_file_cache).lower()}")
        if threads:
            exec_sql(self.con, f"SET threads = {int(threads)}")
        if memory_limit:
            exec_sql(self.con, f"SET memory_limit = '{memory_limit}'")
        for ext in EXTENSIONS:
            exec_sql(self.con, f"INSTALL {ext}")
            exec_sql(self.con, f"LOAD {ext}")
        attach(self.con, catalog, CATALOG_ALIAS)

    def create_namespace(self, namespace: str) -> None:
        exec_sql(self.con, f"CREATE SCHEMA IF NOT EXISTS {CATALOG_ALIAS}.{ident(namespace)}")

    def list_tables(self, namespace: str) -> list[str]:
        rows = exec_sql(
            self.con,
            "SELECT table_name FROM duckdb_tables() WHERE database_name = ? AND schema_name = ? ORDER BY 1",
            [CATALOG_ALIAS, namespace],
        )
        return [r[0] for r in rows]

    def drop_table(self, namespace: str, table: str) -> None:
        exec_sql(self.con, f"DROP TABLE IF EXISTS {CATALOG_ALIAS}.{ident(namespace)}.{ident(table)}")

    def create_table(self, namespace: str, table: str, parquet: Path) -> None:
        create_table.create_table(self.con, namespace, table, parquet)

    def write(self, namespace: str, table: str, parquet: Path) -> None:
        write.append(self.con, namespace, table, parquet)

    def read(self, namespace: str, table: str, limit: int | None = None) -> pa.Table:
        return read.read_table(self.con, namespace, table, limit)

    def use_namespace(self, namespace: str) -> None:
        exec_sql(self.con, f"USE {CATALOG_ALIAS}.{ident(namespace)}")

    def version(self) -> str:
        return f"duckdb {duckdb.__version__}"

    def close(self) -> None:
        self.con.close()
