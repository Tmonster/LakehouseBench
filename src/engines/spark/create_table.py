"""Create an Iceberg table from a parquet file (CREATE TABLE ... USING iceberg AS SELECT)."""

from __future__ import annotations

from pathlib import Path

from pyspark.sql import SparkSession

from engines.base import CATALOG_ALIAS


def create_table(spark: SparkSession, namespace: str, table: str, parquet: Path) -> None:
    spark.sql(
        f"CREATE TABLE {CATALOG_ALIAS}.`{namespace}`.`{table}` USING iceberg "
        f"AS SELECT * FROM parquet.`{Path(parquet).resolve()}`"
    )
