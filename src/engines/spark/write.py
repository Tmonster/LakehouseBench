"""Append the rows of a parquet file to an existing Iceberg table."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import SparkSession

from engines.base import CATALOG_ALIAS


def append(spark: SparkSession, namespace: str, table: str, parquet: Path) -> None:
    spark.sql(
        f"INSERT INTO {CATALOG_ALIAS}.`{namespace}`.`{table}` "
        f"SELECT * FROM parquet.`{Path(parquet).resolve()}`"
    )
