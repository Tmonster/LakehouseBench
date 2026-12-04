"""Create an Iceberg table from a parquet file.

The schema comes from the parquet file; the data is appended in batches inside
one transaction so large files never have to fit in memory at once.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import pyarrow.parquet as pq
from pyiceberg.catalog import Catalog

from .write import append_batches


def create_table(
    catalog: Catalog,
    namespace: str,
    table: str,
    parquet: Path,
    after_create: Callable[[], None] | None = None,
) -> None:
    pf = pq.ParquetFile(parquet)
    tbl = catalog.create_table((namespace, table), schema=pf.schema_arrow)
    if after_create:
        after_create()
    append_batches(tbl, pf)
