"""Fast checks that need no catalog: every engine module is present and well-formed."""

import importlib

import pytest

from engines import ENGINES
from lakebench.benchmarks import BENCHMARKS, namespace, sf_label
from lakebench.verify import compare, normalize

CASES = [(e, b, q) for e in ENGINES for b in BENCHMARKS.values() for q in b.query_ids()]


@pytest.mark.parametrize("engine,bench,q", CASES, ids=lambda x: getattr(x, "name", x))
def test_query_module(engine, bench, q):
    mod = importlib.import_module(f"engines.{engine}.{bench.name}.queries.q{q:02d}")
    assert isinstance(mod.SQL, str) and mod.SQL.strip()
    assert callable(mod.run)
    if engine == "pyiceberg":
        assert mod.TABLES and set(mod.TABLES) <= set(bench.tables)
    if engine == "spark":
        assert '"' not in mod.SQL, "Spark quotes identifiers with backticks"


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("bench", BENCHMARKS.values(), ids=lambda b: b.name)
def test_load_module(engine, bench):
    assert callable(importlib.import_module(f"engines.{engine}.{bench.name}.load.load").load)


@pytest.mark.parametrize("bench", BENCHMARKS.values(), ids=lambda b: b.name)
def test_duckdb_generator(bench):
    assert callable(importlib.import_module(f"engines.duckdb.{bench.name}.load.generate").generate)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("catalog_type", ["rest", "s3tables", "glue"])
def test_catalog_connector(engine, catalog_type):
    importlib.import_module(f"engines.{engine}.catalog_connector.{catalog_type}")


def test_namespace_names():
    assert sf_label(0.01) == "0_01" and sf_label(10) == "10"
    assert namespace("tpch", 0.01, "spark") == "tpch_sf0_01_spark"


def test_compare_tolerates_decimal_vs_double():
    from decimal import Decimal

    ref = normalize([("A", 0.0500813, 14876)])
    got = normalize([("A ", Decimal("0.050081"), 14876)])
    assert compare(ref, got, "select 1") == "ok"
    assert compare(ref, normalize([("A", 0.06, 14876)]), "select 1").startswith("first differing")
    assert compare(normalize([(1,), (2,)]), normalize([(2,), (1,)]), "order by x") == "ok-unordered"
