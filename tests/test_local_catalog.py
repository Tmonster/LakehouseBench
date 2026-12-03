"""End-to-end check against the local Lakekeeper catalog (docker/lakekeeper).

Skipped when the catalog is not running.  Covers DuckDB and PyIceberg; Spark
is covered by `lakebench verify` (it needs a JVM and is slow to start).
"""

import urllib.request

import pytest

from lakebench.config import load_catalog_config
from lakebench.verify import verify


def _catalog_up() -> bool:
    try:
        urllib.request.urlopen("http://localhost:18181/health", timeout=2)
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _catalog_up(), reason="local Lakekeeper not running")


def test_tpch_duckdb_and_pyiceberg(tmp_path):
    ok = verify(load_catalog_config("local"), "tpch", 0.01, ["duckdb", "pyiceberg"], data_root=tmp_path, replace=True)
    assert ok
