"""Small helpers around the DuckDB 2.x connection API."""

from __future__ import annotations

from typing import Any

import duckdb


def exec_sql(con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None) -> list[tuple]:
    """Run a statement and fully consume its result.

    DuckDB 2.x refuses new work on a connection that still has an unfinished
    result, so every statement goes through here.
    """
    return con.execute(sql, params).fetchall() if params else con.execute(sql).fetchall()


def lit(value: str) -> str:
    """Quote a string literal."""
    return "'" + str(value).replace("'", "''") + "'"


def ident(name: str) -> str:
    """Quote an identifier."""
    return '"' + str(name).replace('"', '""') + '"'
