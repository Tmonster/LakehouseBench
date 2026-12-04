"""Catalog configuration (catalogs.toml)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CATALOG_TYPES = ("rest", "s3tables", "glue")
DEFAULT_CONFIG = Path("catalogs.toml")


@dataclass(frozen=True)
class CatalogConfig:
    name: str
    type: str
    uri: str | None = None
    warehouse: str | None = None
    region: str | None = None
    access_delegation: str | None = "vended-credentials"
    auth: str = "none"  # none | oauth2 | token
    oauth2_server_uri: str | None = None
    client_id: str | None = None
    client_secret: str | None = None
    scope: str | None = None
    token: str | None = None
    # s3tables: name the table bucket instead of spelling out the ARN; the ARN
    # (which contains the AWS account id) is resolved at runtime via STS.
    table_bucket: str | None = None
    # s3tables: "on" / "off" -> set icebergCompaction on every table after loading.
    compaction: str | None = None
    # scale factor -> minutes to wait after a namespace is loaded before benchmarking it
    # (gives background maintenance such as S3 Tables compaction time to run).
    settle_minutes: dict[str, float] = field(default_factory=dict)
    extra: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.type not in CATALOG_TYPES:
            raise ValueError(f"catalog {self.name!r}: type must be one of {CATALOG_TYPES}, got {self.type!r}")
        if self.auth not in ("none", "oauth2", "token"):
            raise ValueError(f"catalog {self.name!r}: auth must be none, oauth2 or token")
        if self.type == "rest" and not self.uri:
            raise ValueError(f"catalog {self.name!r}: rest catalogs need a uri")
        if self.type == "s3tables" and self.table_bucket and not self.warehouse and self.region:
            object.__setattr__(self, "warehouse", _table_bucket_arn(self.region, self.table_bucket))
        if self.type in ("s3tables", "glue") and not (self.warehouse and self.region):
            raise ValueError(f"catalog {self.name!r}: {self.type} catalogs need warehouse (or table_bucket) and region")
        if self.compaction not in (None, "on", "off"):
            raise ValueError(f"catalog {self.name!r}: compaction must be 'on' or 'off'")

    def settle_minutes_for(self, scale_factor: float) -> float:
        return float(self.settle_minutes.get(f"{scale_factor:g}", 0))

    @property
    def endpoint(self) -> str:
        """The Iceberg REST endpoint for this catalog."""
        if self.type == "s3tables":
            return self.uri or f"https://s3tables.{self.region}.amazonaws.com/iceberg"
        if self.type == "glue":
            return self.uri or f"https://glue.{self.region}.amazonaws.com/iceberg"
        return self.uri  # type: ignore[return-value]

    @property
    def signing_name(self) -> str | None:
        return {"s3tables": "s3tables", "glue": "glue"}.get(self.type)


def _table_bucket_arn(region: str, bucket: str) -> str:
    import boto3

    account = boto3.client("sts", region_name=region).get_caller_identity()["Account"]
    return f"arn:aws:s3tables:{region}:{account}:bucket/{bucket}"


def _resolve_env(raw: dict) -> dict:
    out = {}
    for k, v in raw.items():
        if k.endswith("_env"):
            out[k.removesuffix("_env")] = os.environ.get(v)
        else:
            out[k] = v
    return out


def load_catalog_config(name: str, path: Path = DEFAULT_CONFIG) -> CatalogConfig:
    with open(path, "rb") as f:
        data = tomllib.load(f)
    catalogs = data.get("catalogs", {})
    if name not in catalogs:
        raise KeyError(f"catalog {name!r} not found in {path}; available: {', '.join(catalogs) or 'none'}")
    raw = _resolve_env(dict(catalogs[name]))
    known = set(CatalogConfig.__dataclass_fields__) - {"name", "extra"}
    if "settle_minutes" in raw:
        raw["settle_minutes"] = {str(k): float(v) for k, v in raw["settle_minutes"].items()}
    extra = {k: str(v) for k, v in raw.items() if k not in known}
    return CatalogConfig(name=name, extra=extra, **{k: v for k, v in raw.items() if k in known})
