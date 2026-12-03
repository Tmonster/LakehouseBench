"""Generic Iceberg REST catalog (Lakekeeper, Polaris, Nessie, Unity, ...)."""

from __future__ import annotations

import duckdb

from lakebench.config import CatalogConfig

from ..sql import exec_sql, lit


def attach(con: duckdb.DuckDBPyConnection, catalog: CatalogConfig, alias: str) -> None:
    options = ["TYPE iceberg", f"ENDPOINT {lit(catalog.endpoint)}"]

    if catalog.auth == "none":
        options.append("AUTHORIZATION_TYPE 'none'")
    else:
        secret = f"{alias}_secret"
        if catalog.auth == "oauth2":
            fields = {
                "CLIENT_ID": catalog.client_id,
                "CLIENT_SECRET": catalog.client_secret,
                "OAUTH2_SERVER_URI": catalog.oauth2_server_uri,
                "OAUTH2_SCOPE": catalog.scope,
            }
        else:  # token
            fields = {"TOKEN": catalog.token}
        body = ", ".join(f"{k} {lit(v)}" for k, v in fields.items() if v)
        exec_sql(con, f"CREATE OR REPLACE SECRET {secret} (TYPE iceberg, {body})")
        options.append(f"SECRET {secret}")

    if catalog.access_delegation in (None, "", "none"):
        # Engines bring their own storage credentials (e.g. a separate S3 secret).
        options.append("ACCESS_DELEGATION_MODE 'none'")

    exec_sql(con, f"ATTACH {lit(catalog.warehouse or '')} AS {alias} ({', '.join(options)})")
