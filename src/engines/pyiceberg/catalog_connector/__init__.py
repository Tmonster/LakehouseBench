"""Open a PyIceberg catalog, picking the connector by catalog type."""

from __future__ import annotations

import importlib

from pyiceberg.catalog import Catalog

from lakebench.config import CatalogConfig


def connect(catalog: CatalogConfig) -> Catalog:
    return importlib.import_module(f"{__name__}.{catalog.type}").connect(catalog)
