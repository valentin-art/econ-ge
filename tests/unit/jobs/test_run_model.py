import json
from pathlib import Path

import duckdb
import polars as pl
import pytest
from click.testing import CliRunner

from src.jobs import run_model

# The job is under test, not the shipped run: a model on one small mart.
SPEC = """
function: src.models.college_gap.run
inputs:
  wages: cps_wages_weekly
params:
  ln_column: ln_wage_real_wk_mean
  college: [4, 5]
  high_school: 2
schemes:
  educ_scheme: cps_educ_educ5
"""


def _set_college_ln_wage(duckdb_path: Path, ln_wage: float) -> None:
    with duckdb.connect(str(duckdb_path)) as connection:
        connection.execute(
            "update marts.cps_wages_weekly set ln_wage_real_wk_mean = ? "
            "where educ_group in (4, 5)",
            [ln_wage],
        )


@pytest.fixture
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(run_model.settings.paths, "root", tmp_path)
    config_root = tmp_path / "config"
    config_root.mkdir()
    (config_root / "college_gap.yaml").write_text(SPEC)
    monkeypatch.setattr(run_model.settings, "models_config_root", config_root)
    models = tmp_path / "dbt" / "models"
    models.mkdir(parents=True)
    (models / "cps_wages_weekly.sql").write_text("select 1")
    monkeypatch.setattr(run_model.settings, "dbt_root", tmp_path / "dbt")
    paths = run_model.settings.paths
    paths.silver.mkdir()
    paths.warehouse.mkdir()
    with duckdb.connect(str(paths.duckdb_path)) as connection:
        connection.execute("create schema marts")
        connection.execute(
            "create table marts.cps_wages_weekly as select * from (values "
            "(2000, 1, 2, 0, 1.0::double, 10.0, 'cps_educ_educ5'), "
            "(2000, 1, 4, 0, 1.5::double, 10.0, 'cps_educ_educ5'), "
            "(2000, 1, 5, 0, 1.5::double, 10.0, 'cps_educ_educ5')) "
            "as t(income_year, sex, educ_group, pexp_bin, ln_wage_real_wk_mean, "
            "weight_sum, educ_scheme)"
        )
    return paths


def _gap(paths) -> list[float]:
    out_dir = paths.outputs / "models" / "college_gap"
    return pl.read_parquet(out_dir / "college_gap.parquet")["gap"].to_list()


def test_job_exports_the_marts_then_runs_the_model(paths):
    result = CliRunner().invoke(run_model.main, ["college_gap"])

    assert result.exit_code == 0, result.output
    snapshot = paths.model_input / "college_gap"
    assert sorted(p.name for p in snapshot.iterdir()) == [
        "_MANIFEST.json",
        "cps_wages_weekly.parquet",
    ]
    assert _gap(paths) == [0.5]
    record = json.loads(
        (paths.outputs / "models" / "college_gap" / "_RUN.json").read_text()
    )
    assert record["diagnostics"] == {"n_years": 1, "n_missing_cells": 0}


def test_no_export_leaves_the_snapshot_alone(paths):
    CliRunner().invoke(run_model.main, ["college_gap"])
    snapshot = paths.model_input / "college_gap"
    before = {p.name: p.read_bytes() for p in snapshot.iterdir()}
    _set_college_ln_wage(paths.duckdb_path, 2.0)

    result = CliRunner().invoke(run_model.main, ["college_gap", "--no-export"])

    assert result.exit_code == 0, result.output
    assert {p.name: p.read_bytes() for p in snapshot.iterdir()} == before
    assert _gap(paths) == [0.5]

    CliRunner().invoke(run_model.main, ["college_gap"])

    assert _gap(paths) == [1.0]


def test_unknown_run_name_lists_the_available_ones(paths):
    result = CliRunner().invoke(run_model.main, ["no_such_run"])

    assert result.exit_code == 1
    assert "Error: unknown run 'no_such_run'" in result.output
    assert "college_gap" in result.output
    assert not paths.model_input.exists()
