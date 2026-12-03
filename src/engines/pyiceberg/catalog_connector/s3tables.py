"""AWS S3 Tables via its Iceberg REST endpoint (SigV4, AWS default credential chain).

Unverified: not yet run against a real table bucket.  Needs the `aws` extra (boto3).
"""

from __future__ import annotations

from pyiceberg.catalog import Catalog

from lakebench.config import CatalogConfig

from .sigv4 import connect_sigv4


def connect(catalog: CatalogConfig) -> Catalog:
    return connect_sigv4(catalog)
