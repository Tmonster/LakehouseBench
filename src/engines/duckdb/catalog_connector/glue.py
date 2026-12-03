"""AWS Glue Data Catalog via its Iceberg REST endpoint. `warehouse` is the AWS account id.

Unverified: written against the DuckDB iceberg extension docs, not yet run
against a real Glue catalog.
"""

from __future__ import annotations

import duckdb

from lakebench.config import CatalogConfig

from ..sql import exec_sql, lit


def attach(con: duckdb.DuckDBPyConnection, catalog: CatalogConfig, alias: str) -> None:
    exec_sql(con, f"CREATE OR REPLACE SECRET {alias}_aws (TYPE s3, PROVIDER credential_chain, REGION {lit(catalog.region)})")
    exec_sql(con, f"ATTACH {lit(catalog.warehouse)} AS {alias} (TYPE iceberg, ENDPOINT_TYPE glue)")
