"""AWS Glue Data Catalog via its Iceberg REST endpoint. `warehouse` is the AWS account id.

Unverified: not yet run against a real Glue catalog.
"""

from __future__ import annotations

from lakebench.config import CatalogConfig

from .sigv4 import sigv4_conf


def spark_conf(catalog: CatalogConfig, alias: str) -> dict[str, str]:
    return sigv4_conf(catalog, alias)
