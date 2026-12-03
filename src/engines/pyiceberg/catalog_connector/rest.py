"""Generic Iceberg REST catalog (Lakekeeper, Polaris, Nessie, Unity, ...)."""

from __future__ import annotations

from pyiceberg.catalog import Catalog, load_catalog

from lakebench.config import CatalogConfig


def connect(catalog: CatalogConfig) -> Catalog:
    props: dict[str, str] = {"type": "rest", "uri": catalog.endpoint}
    if catalog.warehouse:
        props["warehouse"] = catalog.warehouse
    if catalog.access_delegation not in (None, "", "none"):
        props["header.X-Iceberg-Access-Delegation"] = catalog.access_delegation
    if catalog.auth == "oauth2":
        props["credential"] = f"{catalog.client_id}:{catalog.client_secret}"
        if catalog.oauth2_server_uri:
            props["oauth2-server-uri"] = catalog.oauth2_server_uri
        if catalog.scope:
            props["scope"] = catalog.scope
    elif catalog.auth == "token":
        props["token"] = catalog.token
    props.update(catalog.extra)
    return load_catalog(catalog.name, **props)
