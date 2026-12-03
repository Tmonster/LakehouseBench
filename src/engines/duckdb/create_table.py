"""Create an Iceberg table from a parquet file (CREATE TABLE ... AS SELECT)."""

from __future__ import annotations

from pathlib import Path

import duckdb

from engines.base import CATALOG_ALIAS

from .sql import exec_sql, ident, lit


def create_table(con: duckdb.DuckDBPyConnection, namespace: str, table: str, parquet: Path) -> None:
    exec_sql(
        con,
        f"CREATE TABLE {CATALOG_ALIAS}.{ident(namespace)}.{ident(table)} AS "
        f"SELECT * FROM read_parquet({lit(Path(parquet).resolve())})",
    )
