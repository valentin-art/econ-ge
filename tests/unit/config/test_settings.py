from pathlib import Path

from src.config.settings import DataPaths

_REPO_ROOT = Path(__file__).resolve().parents[3]


def test_duckdb_path_matches_dbt_profile(monkeypatch, tmp_path):
    """dbt/profiles.yml: path = {DATA_ROOT}/warehouse/econ_ge.duckdb."""
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))

    paths = DataPaths()

    assert paths.warehouse == tmp_path / "warehouse"
    assert paths.duckdb_path == tmp_path / "warehouse" / "econ_ge.duckdb"

    profile = (_REPO_ROOT / "dbt" / "profiles.yml").read_text(encoding="utf-8")
    rel = paths.duckdb_path.relative_to(tmp_path).as_posix()
    assert f"{{{{ env_var('DATA_ROOT') }}}}/{rel}" in profile
