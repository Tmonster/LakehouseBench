"""Shared settings for AWS catalogs reached through their Iceberg REST endpoints with SigV4."""

from __future__ import annotations

from pyiceberg.catalog import Catalog, load_catalog

from lakebench.config import CatalogConfig


def connect_sigv4(catalog: CatalogConfig) -> Catalog:
    return load_catalog(
        catalog.name,
        type="rest",
        uri=catalog.endpoint,
        warehouse=catalog.warehouse,
        **{
            "rest.sigv4-enabled": "true",
            "rest.signing-name": catalog.signing_name,
            "rest.signing-region": catalog.region,
            "client.region": catalog.region,
            "s3.region": catalog.region,
        },
    )
