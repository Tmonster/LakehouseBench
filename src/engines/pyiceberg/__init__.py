"""PyIceberg engine.

PyIceberg handles everything Iceberg-related: catalog calls, scan planning,
reading data files, and writes.  It has no SQL engine, so queries are run by
scanning each referenced table with PyIceberg (projecting only the columns the
query uses) into Arrow, then executing the SQL with an in-memory DuckDB over
those Arrow tables.  Timings therefore include PyIceberg's planning + IO.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pyarrow as pa
import pyiceberg
from pyiceberg.catalog import Catalog
from pyiceberg.exceptions import NoSuchNamespaceError, NoSuchTableError

from engines.base import Engine
from lakebench.config import CatalogConfig

from . import create_table, read, write
from .catalog_connector import connect


class PyIcebergEngine(Engine):
    name = "pyiceberg"

    def __init__(self, catalog: CatalogConfig):
        super().__init__(catalog)
        self.iceberg: Catalog = connect(catalog)
        self.namespace: str | None = None

    def create_namespace(self, namespace: str) -> None:
        self.iceberg.create_namespace_if_not_exists(namespace)

    def list_tables(self, namespace: str) -> list[str]:
        try:
            return sorted(ident[-1] for ident in self.iceberg.list_tables(namespace))
        except NoSuchNamespaceError:
            return []

    def drop_table(self, namespace: str, table: str) -> None:
        try:
            self.iceberg.purge_table((namespace, table))
        except NoSuchTableError:
            pass

    def create_table(self, namespace: str, table: str, parquet: Path) -> None:
        create_table.create_table(self.iceberg, namespace, table, parquet)

    def write(self, namespace: str, table: str, parquet: Path) -> None:
        write.append(self.iceberg, namespace, table, parquet)

    def read(self, namespace: str, table: str, limit: int | None = None) -> pa.Table:
        return read.read_table(self.iceberg, namespace, table, limit=limit)

    def use_namespace(self, namespace: str) -> None:
        self.namespace = namespace

    def query(self, tables: dict[str, list[str]], sql: str) -> list[tuple]:
        """Scan `tables` ({table: [columns]}) with PyIceberg, then run `sql` over them."""
        if self.namespace is None:
            raise RuntimeError("call use_namespace() before running queries")
        con = duckdb.connect()
        try:
            for table, columns in tables.items():
                con.register(table, read.read_table(self.iceberg, self.namespace, table, columns=columns))
            return con.execute(sql).fetchall()
        finally:
            con.close()

    def version(self) -> str:
        return f"pyiceberg {pyiceberg.__version__} (compute: duckdb {duckdb.__version__})"
