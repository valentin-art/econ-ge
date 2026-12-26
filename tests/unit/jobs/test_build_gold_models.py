from pathlib import Path

import pytest
from click.testing import CliRunner

from src.jobs import build_gold_models

GOOD = """
silver: s
tables:
  t:
    source: src_t
    cells: [year]
    blocks:
      a: {weight: w}
"""


@pytest.fixture
def config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(build_gold_models.settings, "gold_config_root", tmp_path)
    monkeypatch.setattr(build_gold_models.settings, "dbt_root", tmp_path / "dbt")
    return tmp_path


def test_writes_into_the_dbt_project(config_dir):
    (config_dir / "a.yaml").write_text(GOOD)

    result = CliRunner().invoke(build_gold_models.main)

    assert result.exit_code == 0, result.output
    assert (config_dir / "dbt" / "models" / "generated" / "t.sql").exists()


def test_bad_yaml_is_a_message(config_dir):
    (config_dir / "a.yaml").write_text("silver: s\n")

    result = CliRunner().invoke(build_gold_models.main)

    assert result.exit_code == 1
    assert "config/gold/a.yaml" in result.output
    assert "tables" in result.output
