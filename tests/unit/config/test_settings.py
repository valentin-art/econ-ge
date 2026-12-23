from pathlib import Path

from src.config.settings import DataPaths
from src.extractors.bea import bea_api
from src.extractors.ipums import ipums_api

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


def test_layer_paths_follow_d23_names(monkeypatch, tmp_path):
    """D-23: data layers are raw/bronze/silver/gold/model_input."""
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))

    paths = DataPaths()

    assert paths.raw == tmp_path / "raw"
    assert paths.model_input == tmp_path / "model_input"
    assert paths.cps_raw_dir("mw") == tmp_path / "raw" / "cps" / "mw"
    assert (
        paths.cps_raw_dictionaries_dir("mw")
        == tmp_path / "raw" / "cps" / "mw" / "dictionaries"
    )


def test_old_layer_names_are_removed(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))

    paths = DataPaths()

    for name in ("external", "features", "cps_external_dir"):
        assert not hasattr(paths, name)


def test_extractor_default_storage_dirs_use_raw(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    paths = DataPaths()
    monkeypatch.setattr(bea_api.settings, "paths", paths)
    monkeypatch.setattr(ipums_api.settings, "paths", paths)

    assert bea_api.BEAExtractor(api_key="k").storage_dir == tmp_path / "raw" / "bea"
    assert (
        ipums_api.IPUMSExtractor(api_key="k").storage_dir == tmp_path / "raw" / "ipums"
    )
