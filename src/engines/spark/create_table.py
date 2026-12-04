"""Create an Iceberg table from a parquet file: create it with the file's schema, then append.

A single atomic CREATE TABLE ... AS SELECT would need the catalog to support
staged creates, which S3 Tables does not, so every catalog takes this route.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from pyspark.sql import SparkSession

from engines.base import CATALOG_ALIAS

from .write import append


def create_table(
    spark: SparkSession,
    namespace: str,
    table: str,
    parquet: Path,
    after_create: Callable[[], None] | None = None,
) -> None:
    schema = spark.read.parquet(str(Path(parquet).resolve())).schema
    spark.catalog.createTable(f"{CATALOG_ALIAS}.`{namespace}`.`{table}`", source="iceberg", schema=schema)
    if after_create:
        after_create()
    append(spark, namespace, table, parquet)
