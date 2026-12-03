"""Append the rows of a parquet file to an existing Iceberg table."""

from __future__ import annotations

from pathlib import Path

import duckdb

from engines.base import CATALOG_ALIAS

from .sql import exec_sql, ident, lit


def append(con: duckdb.DuckDBPyConnection, namespace: str, table: str, parquet: Path) -> None:
    exec_sql(
        con,
        f"INSERT INTO {CATALOG_ALIAS}.{ident(namespace)}.{ident(table)} "
        f"SELECT * FROM read_parquet({lit(Path(parquet).resolve())})",
    )
