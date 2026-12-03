"""Read an Iceberg table into Arrow."""

from __future__ import annotations

import pyarrow as pa
from pyspark.sql import SparkSession

from engines.base import CATALOG_ALIAS


def read_table(spark: SparkSession, namespace: str, table: str, limit: int | None = None) -> pa.Table:
    df = spark.table(f"{CATALOG_ALIAS}.`{namespace}`.`{table}`")
    if limit is not None:
        df = df.limit(limit)
    return df.toArrow()
