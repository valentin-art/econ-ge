"""Marts -> model-input snapshot and its manifest (D-75, D-76)."""

import hashlib
import json

import duckdb
import polars as pl
import pytest
from polars.testing import assert_frame_equal

from src.pipelines.model_input_pipeline import export_model_input
from src.pipelines.model_pipeline import load_model_spec, run_model

FIXTURES = "tests.unit.pipelines.fixtures."


def _warehouse(path, rows=((2001, 1), (2000, 2), (2000, 1))):
    with duckdb.connect(str(path)) as connection:
        for schema in ("staging", "intermediate", "marts"):
            connection.execute(f"create schema {schema}")
        connection.execute("create table marts.toy_mart (year integer, x integer)")
        connection.executemany("insert into marts.toy_mart values (?, ?)", list(rows))
        connection.execute("create table marts.other_mart as select 1 as y")
        connection.execute("create view staging.stg_toy as select 1 as a")
        connection.execute(
            "create view intermediate.int_toy as select 'ftfy' as cps_weekly_sample"
        )
        connection.execute("create view main.unrelated as select 1 as a")
    return path


def _report(folder, **years):
    folder.mkdir(parents=True)
    entries = {
        year.removeprefix("y"): {"context_hash": context, "pipeline_hash": pipeline}
        for year, (context, pipeline) in years.items()
    }
    (folder / "_RUN_REPORT.json").write_text(json.dumps({"years": entries}))


@pytest.fixture
def paths(tmp_path):
    silver = tmp_path / "silver"
    silver.mkdir()
    return {
        "duckdb_path": _warehouse(tmp_path / "warehouse.duckdb"),
        "silver_dir": silver,
        "out_dir": tmp_path / "model_input" / "toy_run",
    }


def _snapshot(folder):
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_export_copies_whole_marts_sorted_by_all_columns(paths):
    export_model_input(["toy_mart"], **paths)

    assert_frame_equal(
        pl.read_parquet(paths["out_dir"] / "toy_mart.parquet"),
        pl.DataFrame(
            {"year": [2000, 2000, 2001], "x": [1, 2, 1]},
            schema={"year": pl.Int32, "x": pl.Int32},
        ),
    )


def test_manifest_lists_sha256_and_rows_of_each_file(paths):
    export_model_input(["toy_mart", "other_mart"], **paths)

    out_dir = paths["out_dir"]
    manifest = json.loads((out_dir / "_MANIFEST.json").read_text())
    assert manifest["files"] == {
        name: {
            "sha256": hashlib.sha256((out_dir / name).read_bytes()).hexdigest(),
            "rows": rows,
        }
        for name, rows in (("toy_mart.parquet", 3), ("other_mart.parquet", 1))
    }


def test_sha256_does_not_depend_on_the_row_order_in_the_warehouse(paths, tmp_path):
    first = export_model_input(["toy_mart"], **paths)
    reordered = _warehouse(
        tmp_path / "reordered.duckdb", rows=((2000, 1), (2000, 2), (2001, 1))
    )

    second = export_model_input(["toy_mart"], **paths | {"duckdb_path": reordered})

    assert first["files"] == second["files"]


def test_manifest_holds_the_sql_of_staging_and_intermediate_views(paths):
    manifest = export_model_input(["toy_mart"], **paths)

    assert set(manifest["views"]) == {"staging.stg_toy", "intermediate.int_toy"}
    assert "ftfy" in manifest["views"]["intermediate.int_toy"]


def test_manifest_holds_distinct_silver_hashes_and_untraced_folders(paths):
    silver = paths["silver_dir"]
    _report(silver / "cps", y1975=("c2", "p"), y1976=("c1", "p"), y1977=("c1", "p"))
    (silver / "bea").mkdir()

    manifest = export_model_input(["toy_mart"], **paths)

    assert manifest["silver_hashes"] == [
        {"source": "cps", "context_hash": "c1", "pipeline_hash": "p"},
        {"source": "cps", "context_hash": "c2", "pipeline_hash": "p"},
    ]
    assert manifest["untraced_silver"] == ["bea"]


def test_export_removes_marts_no_longer_requested(paths):
    export_model_input(["toy_mart", "other_mart"], **paths)

    export_model_input(["toy_mart"], **paths)

    assert sorted(_snapshot(paths["out_dir"])) == ["_MANIFEST.json", "toy_mart.parquet"]


@pytest.mark.parametrize(
    ("marts", "override", "error", "match"),
    [
        (["toy_mart", "no_such_mart"], {}, ValueError, "no_such_mart"),
        (["toy_mart"], {"duckdb_path": "gone.duckdb"}, FileNotFoundError, "gone"),
    ],
)
def test_failed_export_keeps_the_old_snapshot(
    paths, tmp_path, marts, override, error, match
):
    export_model_input(["other_mart"], **paths)
    before = _snapshot(paths["out_dir"])
    override = {key: tmp_path / name for key, name in override.items()}

    with pytest.raises(error, match=match):
        export_model_input(marts, **paths | override)

    assert _snapshot(paths["out_dir"]) == before


def test_export_leaves_the_warehouse_closed(paths):
    export_model_input(["toy_mart"], **paths)

    # DuckDB refuses a read-write connection while a read-only one is open.
    duckdb.connect(str(paths["duckdb_path"])).close()


def test_export_opens_the_warehouse_read_only(paths):
    # DuckDB refuses a second connection in one process whose mode differs.
    with duckdb.connect(str(paths["duckdb_path"]), read_only=True):
        export_model_input(["toy_mart"], **paths)


def test_connector_runs_a_model_on_the_snapshot(paths, tmp_path):
    export_model_input(["toy_mart"], **paths)
    config = tmp_path / "toy_run.yaml"
    config.write_text(
        f"function: {FIXTURES}toy_models.double\n"
        "inputs: {numbers: toy_mart}\nparams: {factor: 2}\n"
    )
    spec = load_model_spec(config, allowed_prefixes=(FIXTURES,))

    record = run_model(spec, paths["out_dir"], tmp_path / "outputs")

    assert record["diagnostics"] == {"x_sum": 4.0}
    assert pl.read_parquet(tmp_path / "outputs" / "y.parquet")["y"].to_list() == [
        2,
        4,
        2,
    ]
