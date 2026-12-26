from pathlib import Path

import pandas as pd
import pytest
import structlog
from click.testing import CliRunner

from src.config.settings import settings
from src.jobs import ipums_bronze
from src.jobs.ipums_bronze import main


@pytest.fixture(autouse=True)
def _keep_structlog_config(monkeypatch: pytest.MonkeyPatch) -> None:
    # configure_logging caches loggers, which blinds capture_logs in later tests;
    # an earlier job test may have configured it already, hence the reset.
    monkeypatch.setattr(ipums_bronze, "configure_logging", structlog.reset_defaults)
    structlog.reset_defaults()


def _bronze_year(root: Path, collection: str, year: int, columns: list[str]) -> None:
    path = root / "bronze" / "ipums" / collection
    path.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({c: [1] for c in columns}).to_parquet(path / f"{year}.parquet")


def test_check_fails_when_bronze_is_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings.paths, "root", tmp_path)

    result = CliRunner().invoke(main, ["check", "--collection", "cps"])

    # Not just "it failed": a broken parsing config fails the command too,
    # without ever reaching the guard under test.
    assert result.exit_code != 0
    assert "no bronze year found" in result.output


def test_check_exits_nonzero_when_a_year_deviates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No config for "probe", so the contract is derived: 2005/2007 outvote 2006.
    monkeypatch.setattr(settings.paths, "root", tmp_path)
    _bronze_year(tmp_path, "probe", 2005, ["YEAR", "AGE", "SEX"])
    _bronze_year(tmp_path, "probe", 2006, ["YEAR", "AGE"])
    _bronze_year(tmp_path, "probe", 2007, ["YEAR", "AGE", "SEX"])

    result = CliRunner().invoke(main, ["check", "--collection", "probe"])

    assert result.exit_code == 1
    assert "2006" in result.output
    assert "SEX" in result.output


def test_parse_passes_the_declared_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple] = []
    config = tmp_path / "parsing" / "ipums" / "probe.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("collection: probe\nexpected_columns: [YEAR, AGE]\n")
    monkeypatch.setattr(settings.paths, "root", tmp_path / "data")
    monkeypatch.setattr(settings, "parsing_config_root", tmp_path / "parsing")
    monkeypatch.setattr(
        ipums_bronze,
        "parse_ipums_extracts",
        lambda *args, **kwargs: calls.append((args, kwargs)) or [],
    )

    result = CliRunner().invoke(main, ["parse", "--collection", "probe"])

    assert result.exit_code == 0, result.output
    assert calls == [
        (
            (
                tmp_path / "data" / "raw" / "ipums",
                tmp_path / "data" / "bronze" / "ipums",
                "probe",
            ),
            {"expected_columns": frozenset({"YEAR", "AGE"})},
        )
    ]


def test_parse_without_extracts_fails_with_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings.paths, "root", tmp_path)

    result = CliRunner().invoke(main, ["parse", "--collection", "probe"])

    assert result.exit_code == 1
    assert "No downloaded IPUMS extract" in result.output
