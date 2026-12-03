"""AWS S3 Tables via its Iceberg REST endpoint (SigV4, AWS default credential chain).

Unverified: not yet run against a real table bucket.
"""

from __future__ import annotations

from lakebench.config import CatalogConfig

from .sigv4 import sigv4_conf


def spark_conf(catalog: CatalogConfig, alias: str) -> dict[str, str]:
    return sigv4_conf(catalog, alias)
