"""Generic Iceberg REST catalog (Lakekeeper, Polaris, Nessie, Unity, ...)."""

from __future__ import annotations

from lakebench.config import CatalogConfig


def spark_conf(catalog: CatalogConfig, alias: str) -> dict[str, str]:
    p = f"spark.sql.catalog.{alias}"
    conf = {
        p: "org.apache.iceberg.spark.SparkCatalog",
        f"{p}.type": "rest",
        f"{p}.uri": catalog.endpoint,
        f"{p}.io-impl": "org.apache.iceberg.aws.s3.S3FileIO",
    }
    if catalog.warehouse:
        conf[f"{p}.warehouse"] = catalog.warehouse
    if catalog.access_delegation not in (None, "", "none"):
        conf[f"{p}.header.X-Iceberg-Access-Delegation"] = catalog.access_delegation
    if catalog.auth == "oauth2":
        conf[f"{p}.credential"] = f"{catalog.client_id}:{catalog.client_secret}"
        if catalog.oauth2_server_uri:
            conf[f"{p}.oauth2-server-uri"] = catalog.oauth2_server_uri
        if catalog.scope:
            conf[f"{p}.scope"] = catalog.scope
    elif catalog.auth == "token":
        conf[f"{p}.token"] = catalog.token
    for key, value in catalog.extra.items():
        conf[f"{p}.{key}"] = value
    return conf
