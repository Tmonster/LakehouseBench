"""Shared settings for AWS catalogs reached through their Iceberg REST endpoints with SigV4."""

from __future__ import annotations

from lakebench.config import CatalogConfig


def sigv4_conf(catalog: CatalogConfig, alias: str) -> dict[str, str]:
    p = f"spark.sql.catalog.{alias}"
    return {
        p: "org.apache.iceberg.spark.SparkCatalog",
        f"{p}.type": "rest",
        f"{p}.uri": catalog.endpoint,
        f"{p}.warehouse": catalog.warehouse,
        f"{p}.rest.sigv4-enabled": "true",
        f"{p}.rest.signing-name": catalog.signing_name,
        f"{p}.rest.signing-region": catalog.region,
        f"{p}.io-impl": "org.apache.iceberg.aws.s3.S3FileIO",
        f"{p}.client.region": catalog.region,
    }
