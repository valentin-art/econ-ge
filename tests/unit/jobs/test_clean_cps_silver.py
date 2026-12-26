from pathlib import Path

import polars as pl
import pytest
import structlog
from click.testing import CliRunner

from src.jobs import clean_cps_silver

CONFIG_ROOT = Path(__file__).resolve().parents[3] / "config" / "cleaning"


@pytest.fixture(autouse=True)
def _keep_structlog_config(monkeypatch: pytest.MonkeyPatch) -> None:
    # configure_logging caches loggers, which blinds capture_logs in later tests;
    # an earlier job test may have configured it already, hence the reset.
    monkeypatch.setattr(clean_cps_silver, "configure_logging", structlog.reset_defaults)
    structlog.reset_defaults()


def test_job_writes_requested_year_under_settings_silver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clean_cps_silver.settings.paths, "root", tmp_path)
    monkeypatch.setattr(clean_cps_silver.settings, "cleaning_config_root", CONFIG_ROOT)
    bronze = clean_cps_silver.settings.paths.ipums_bronze_dir("cps")
    bronze.mkdir(parents=True)
    for year in (2000, 2005):
        pl.DataFrame(
            {
                "YEAR": [year],
                "SERIAL": [1],
                "PERNUM": [1],
                "AGE": [30],
                "POPSTAT": [1],
                "ASECWT": [100.0],
                "INCWAGE": [20000],
                "INCLONGJ": [0.0],
                "OINCWAGE": [0.0],
                "SRCEARN": [1],
                "CLASSWLY": [22],
                "SEX": [1],
                "EDUC": [73],
                "RACE": [100],
                "UHRSWORKLY": [40],
                "WKSWORK1": [52],
                "WKSWORK2": [6],
                "EMPSTAT": [10],
                "AHRSWORKT": [40],
                "FULLPART": [1],
            }
        ).write_parquet(bronze / f"{year}.parquet")

    result = CliRunner().invoke(clean_cps_silver.main, ["--year", "2005"])

    assert result.exit_code == 0, result.output
    out = tmp_path / "silver" / "cps"
    assert [p.name for p in out.glob("*.parquet")] == ["2005.parquet"]
    assert (out / "_RUN_REPORT.json").exists()
