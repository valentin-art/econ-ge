from src.config.settings import DataPaths


def test_duckdb_path_matches_dbt_profile(monkeypatch, tmp_path):
    """dbt/profiles.yml: path = {DATA_ROOT}/warehouse/econ_ge.duckdb."""
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))

    paths = DataPaths()

    assert paths.warehouse == tmp_path / "warehouse"
    assert paths.duckdb_path == tmp_path / "warehouse" / "econ_ge.duckdb"
