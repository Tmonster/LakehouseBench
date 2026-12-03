"""Attach a catalog to a DuckDB connection, picking the connector by catalog type."""

from __future__ import annotations

import importlib

import duckdb

from lakebench.config import CatalogConfig


def attach(con: duckdb.DuckDBPyConnection, catalog: CatalogConfig, alias: str) -> None:
    importlib.import_module(f"{__name__}.{catalog.type}").attach(con, catalog, alias)
