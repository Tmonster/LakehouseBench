"""Read an Iceberg table into Arrow, optionally projecting columns."""

from __future__ import annotations

import pyarrow as pa
from pyiceberg.catalog import Catalog


def read_table(
    catalog: Catalog,
    namespace: str,
    table: str,
    columns: list[str] | None = None,
    limit: int | None = None,
) -> pa.Table:
    tbl = catalog.load_table((namespace, table))
    scan = tbl.scan(selected_fields=tuple(columns) if columns else ("*",), limit=limit)
    return scan.to_arrow()
