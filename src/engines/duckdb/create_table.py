"""Create an Iceberg table from a parquet file: create it empty with the file's schema, then append.

Creating first (rather than a one-shot CREATE TABLE ... AS SELECT) lets
catalog settings such as S3 Tables compaction be applied before data lands.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import duckdb

from engines.base import CATALOG_ALIAS

from .sql import exec_sql, ident, lit
from .write import append


def create_table(
    con: duckdb.DuckDBPyConnection,
    namespace: str,
    table: str,
    parquet: Path,
    after_create: Callable[[], None] | None = None,
) -> None:
    exec_sql(
        con,
        f"CREATE TABLE {CATALOG_ALIAS}.{ident(namespace)}.{ident(table)} AS "
        f"SELECT * FROM read_parquet({lit(Path(parquet).resolve())}) LIMIT 0",
    )
    if after_create:
        after_create()
    append(con, namespace, table, parquet)
