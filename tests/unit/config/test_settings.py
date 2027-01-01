from pathlib import Path

import pytest

from src.config.settings import DataPaths, PsidPaths, PsidRootError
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


def psid_paths(monkeypatch, root) -> PsidPaths:
    """PsidPaths under a test value; the real PSID_ROOT of `.env` is never used."""
    if root is None:
        monkeypatch.delenv("PSID_ROOT", raising=False)
    else:
        monkeypatch.setenv("PSID_ROOT", str(root))
    return PsidPaths()


def test_psid_folders_are_under_psid_root(monkeypatch, tmp_path):
    """D-136: the PSID folders are under PSID_ROOT, whatever DATA_ROOT says."""
    monkeypatch.setenv("DATA_ROOT", str(tmp_path / "data"))

    paths = psid_paths(monkeypatch, tmp_path / "psid")

    assert paths.raw == tmp_path / "psid" / "raw"
    assert paths.bronze == tmp_path / "psid" / "bronze"
    assert paths.silver("psid") == tmp_path / "psid" / "silver" / "psid"
    assert paths.reports("psid_b") == tmp_path / "psid" / "reports" / "psid_b"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "root", [None, "", "psid", "~/psid", _REPO_ROOT, _REPO_ROOT / "data" / "psid"]
)
def test_bad_psid_root_fails_on_use(monkeypatch, root):
    paths = psid_paths(monkeypatch, root)

    for name in ("raw", "bronze"):
        with pytest.raises(PsidRootError, match="PSID_ROOT"):
            getattr(paths, name)
    for folder in (paths.silver, paths.reports):
        with pytest.raises(PsidRootError, match="PSID_ROOT"):
            folder("psid")


def test_symlink_into_the_repository_counts(monkeypatch, tmp_path):
    (tmp_path / "link").symlink_to(_REPO_ROOT)
    (tmp_path / "psid").mkdir()
    (tmp_path / "psid" / "bronze").symlink_to(_REPO_ROOT / "data")

    with pytest.raises(PsidRootError):
        psid_paths(monkeypatch, tmp_path / "link").raw
    with pytest.raises(PsidRootError):
        psid_paths(monkeypatch, tmp_path / "psid").bronze
