"""Spark engine: local-mode PySpark with the Iceberg Spark runtime."""

from __future__ import annotations

import os
from pathlib import Path

import pyarrow as pa
import pyspark
from pyspark.sql import SparkSession

from engines.base import CATALOG_ALIAS, Engine
from lakebench.config import CatalogConfig

from . import create_table, read, write
from .catalog_connector import spark_conf

ICEBERG_VERSION = "1.11.0"
SPARK_BINARY = "4.1"  # must match the installed pyspark minor version
SCALA_BINARY = "2.13"


class SparkEngine(Engine):
    name = "spark"

    def __init__(
        self,
        catalog: CatalogConfig,
        master: str = "local[*]",
        driver_memory: str = "8g",
        shuffle_partitions: int | None = None,
    ):
        super().__init__(catalog)
        packages = [
            f"org.apache.iceberg:iceberg-spark-runtime-{SPARK_BINARY}_{SCALA_BINARY}:{ICEBERG_VERSION}",
            f"org.apache.iceberg:iceberg-aws-bundle:{ICEBERG_VERSION}",
        ]
        builder = (
            SparkSession.builder.appName("lakebench")
            .master(master)
            .config("spark.driver.memory", driver_memory)
            .config("spark.jars.packages", ",".join(packages))
            .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
            .config("spark.sql.shuffle.partitions", str(shuffle_partitions or os.cpu_count() or 8))
            .config("spark.ui.enabled", "false")
            .config("spark.ui.showConsoleProgress", "false")
        )
        for key, value in spark_conf(catalog, CATALOG_ALIAS).items():
            builder = builder.config(key, value)
        self.spark = builder.getOrCreate()
        self.spark.sparkContext.setLogLevel("ERROR")

    def sql(self, statement: str):
        return self.spark.sql(statement)

    def create_namespace(self, namespace: str) -> None:
        self.sql(f"CREATE NAMESPACE IF NOT EXISTS {CATALOG_ALIAS}.`{namespace}`")

    def list_tables(self, namespace: str) -> list[str]:
        try:
            rows = self.sql(f"SHOW TABLES IN {CATALOG_ALIAS}.`{namespace}`").collect()
        except Exception as e:  # namespace does not exist
            if "NoSuchNamespace" in str(e) or "SCHEMA_NOT_FOUND" in str(e):
                return []
            raise
        return sorted(r.tableName for r in rows)

    def drop_table(self, namespace: str, table: str) -> None:
        self.sql(f"DROP TABLE IF EXISTS {CATALOG_ALIAS}.`{namespace}`.`{table}` PURGE")

    def create_table(self, namespace: str, table: str, parquet: Path) -> None:
        create_table.create_table(self.spark, namespace, table, parquet)

    def write(self, namespace: str, table: str, parquet: Path) -> None:
        write.append(self.spark, namespace, table, parquet)

    def read(self, namespace: str, table: str, limit: int | None = None) -> pa.Table:
        return read.read_table(self.spark, namespace, table, limit)

    def use_namespace(self, namespace: str) -> None:
        self.sql(f"USE {CATALOG_ALIAS}.`{namespace}`")

    def version(self) -> str:
        return f"spark {pyspark.__version__} + iceberg {ICEBERG_VERSION}"

    def close(self) -> None:
        self.spark.stop()
