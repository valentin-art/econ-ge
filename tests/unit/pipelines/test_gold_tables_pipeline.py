"""The generated dbt models (D-103, D-104)."""

from pathlib import Path

import pytest
import yaml

from src.pipelines.gold_tables_pipeline import (
    GENERATED_DIR,
    TESTS_NAME,
    build_gold_models,
    render_gold_models,
)

REPO = Path(__file__).resolve().parents[3]

GOOD = """
silver: s
tables:
  t:
    source: src_t
    cells: [year, sex]
    blocks:
      a: {weight: w}
"""


def _files(directory: Path) -> dict[str, str]:
    return {path.name: path.read_text() for path in directory.iterdir()}


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    config_dir = tmp_path / "gold"
    config_dir.mkdir()
    (config_dir / "a.yaml").write_text(GOOD)
    return config_dir, tmp_path / "dbt"


def test_committed_files_are_current():
    rendered = render_gold_models(REPO / "config" / "gold")

    assert _files(REPO / "dbt" / GENERATED_DIR) == rendered


def test_writes_model_and_tests(dirs):
    config_dir, dbt_dir = dirs

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    files = _files(dbt_dir / GENERATED_DIR)
    assert set(files) == {"t.sql", TESTS_NAME}
    for content in files.values():
        first = content.splitlines()[0]
        assert "config/gold/a.yaml" in first
        assert "src.jobs.build_gold_models" in first
        assert "do not edit by hand" in first
    assert "{{ config(materialized='table', schema='marts') }}" in files["t.sql"]
    assert "from {{ ref('src_t') }} as src" in files["t.sql"]

    error = {"severity": "error"}
    (model,) = yaml.safe_load(files[TESTS_NAME])["models"]
    assert model["name"] == "t"
    assert model["tests"] == [
        {
            "dbt_utils.unique_combination_of_columns": {
                "arguments": {"combination_of_columns": ["year", "sex"]},
                "config": error,
            }
        }
    ]
    assert model["columns"] == [
        {"name": name, "tests": [{"not_null": {"config": error}}]}
        for name in ("year", "sex")
    ]


def test_bad_yaml_writes_nothing(dirs):
    config_dir, dbt_dir = dirs
    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)
    before = _files(dbt_dir / GENERATED_DIR)
    (config_dir / "a.yaml").write_text(GOOD.replace("  t:", "  other:"))
    (config_dir / "b.yaml").write_text("silver: s\n")

    with pytest.raises(ValueError, match=r"config/gold/b\.yaml"):
        build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert _files(dbt_dir / GENERATED_DIR) == before


def test_removed_table_is_deleted_and_nothing_else(dirs):
    config_dir, dbt_dir = dirs
    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)
    hand_written = dbt_dir / "models" / "kept.sql"
    hand_written.write_text("select 1")
    (config_dir / "a.yaml").write_text(GOOD.replace("  t:", "  other:"))

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert set(_files(dbt_dir / GENERATED_DIR)) == {"other.sql", TESTS_NAME}
    assert hand_written.exists()
