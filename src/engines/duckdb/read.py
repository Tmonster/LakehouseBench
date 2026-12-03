"""Read an Iceberg table into Arrow."""

from __future__ import annotations

import duckdb
import pyarrow as pa

from engines.base import CATALOG_ALIAS

from .sql import ident


def read_table(con: duckdb.DuckDBPyConnection, namespace: str, table: str, limit: int | None = None) -> pa.Table:
    sql = f"SELECT * FROM {CATALOG_ALIAS}.{ident(namespace)}.{ident(table)}"
    if limit is not None:
        sql += f" LIMIT {int(limit)}"
    return con.sql(sql).to_arrow_table()
