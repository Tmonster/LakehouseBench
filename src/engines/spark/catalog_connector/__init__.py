"""Spark catalog settings, picked by catalog type.

Spark wires catalogs up through session config, so connectors return the
`spark.sql.catalog.<alias>.*` entries to apply before the session starts.
"""

from __future__ import annotations

import importlib

from lakebench.config import CatalogConfig


def spark_conf(catalog: CatalogConfig, alias: str) -> dict[str, str]:
    return importlib.import_module(f"{__name__}.{catalog.type}").spark_conf(catalog, alias)
