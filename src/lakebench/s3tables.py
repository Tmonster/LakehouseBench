"""S3 Tables control-plane helpers: table buckets and per-table maintenance (compaction)."""

from __future__ import annotations

import boto3
from botocore.exceptions import ClientError

from lakebench.config import CatalogConfig


def _client(catalog: CatalogConfig):
    return boto3.client("s3tables", region_name=catalog.region)


def ensure_bucket(catalog: CatalogConfig) -> str:
    """Create the catalog's table bucket if it does not exist; return its ARN."""
    if not catalog.table_bucket:
        raise ValueError(f"catalog {catalog.name!r} has no table_bucket")
    client = _client(catalog)
    try:
        client.get_table_bucket(tableBucketARN=catalog.warehouse)
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("NotFoundException", "NoSuchBucket", "NotFound"):
            raise
        client.create_table_bucket(name=catalog.table_bucket)
    return catalog.warehouse


def set_compaction(catalog: CatalogConfig, namespace: str, tables: list[str], enabled: bool) -> None:
    client = _client(catalog)
    for table in tables:
        client.put_table_maintenance_configuration(
            tableBucketARN=catalog.warehouse,
            namespace=namespace,
            name=table,
            type="icebergCompaction",
            value={"status": "enabled" if enabled else "disabled"},
        )


def maintenance_status(catalog: CatalogConfig, namespace: str, tables: list[str]) -> dict[str, dict]:
    """Per table: configured compaction status and the latest maintenance job status."""
    client = _client(catalog)
    out = {}
    for table in tables:
        cfg = client.get_table_maintenance_configuration(
            tableBucketARN=catalog.warehouse, namespace=namespace, name=table
        )["configuration"]
        jobs = client.get_table_maintenance_job_status(
            tableBucketARN=catalog.warehouse, namespace=namespace, name=table
        )["status"]
        out[table] = {
            "compaction_config": cfg.get("icebergCompaction", {}).get("status"),
            "jobs": {
                kind: {
                    "status": j.get("status"),
                    "last_run": j["lastRunTimestamp"].isoformat() if j.get("lastRunTimestamp") else None,
                    "failure": j.get("failureMessage"),
                }
                for kind, j in jobs.items()
            },
        }
    return out
