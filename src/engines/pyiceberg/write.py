"""Append the rows of a parquet file to an existing Iceberg table."""

from __future__ import annotations

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from pyiceberg.catalog import Catalog
from pyiceberg.table import Table

# rows per append; one transaction commits all of them as a single change
BATCH_ROWS = 5_000_000


def append_batches(tbl: Table, pf: pq.ParquetFile) -> None:
    with tbl.transaction() as tx:
        appended = False
        for batch in pf.iter_batches(batch_size=BATCH_ROWS):
            tx.append(pa.Table.from_batches([batch]))
            appended = True
        if not appended:  # empty file: still commit the (empty) schema'd table
            tx.append(pf.schema_arrow.empty_table())


def append(catalog: Catalog, namespace: str, table: str, parquet: Path) -> None:
    append_batches(catalog.load_table((namespace, table)), pq.ParquetFile(parquet))
