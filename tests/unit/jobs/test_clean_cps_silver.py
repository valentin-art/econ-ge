import json
import shutil
from pathlib import Path

import polars as pl
import pytest
import structlog
from click.testing import CliRunner
from occupation_stub import CROSSWALKS

from src.jobs import clean_cps_silver

CONFIG_ROOT = Path(__file__).resolve().parents[3] / "config" / "cleaning"


@pytest.fixture(autouse=True)
def _keep_structlog_config(monkeypatch: pytest.MonkeyPatch) -> None:
    # configure_logging caches loggers, which blinds capture_logs in later tests;
    # an earlier job test may have configured it already, hence the reset. The job
    # itself must not reset, which would drop capture_logs' processor.
    monkeypatch.setattr(clean_cps_silver, "configure_logging", lambda: None)
    structlog.reset_defaults()


def test_job_writes_requested_year_under_settings_silver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(clean_cps_silver.settings.paths, "root", tmp_path)
    config_root = tmp_path / "config"
    shutil.copytree(CONFIG_ROOT / "cps", config_root / "cps")
    shutil.copytree(CROSSWALKS, config_root / "crosswalks")
    monkeypatch.setattr(clean_cps_silver.settings, "cleaning_config_root", config_root)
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
                "OCC": [1],
                "OCCLY": [1],
            }
        ).write_parquet(bronze / f"{year}.parquet")

    result = CliRunner().invoke(clean_cps_silver.main, ["--year", "2005"])

    assert result.exit_code == 0, result.output
    out = tmp_path / "silver" / "cps"
    assert [p.name for p in out.glob("*.parquet")] == ["2005.parquet"]
    assert (out / "_RUN_REPORT.json").exists()

    # D-94: the folder that built the year, comments included, byte for byte.
    name = json.loads((out / "_RUN_REPORT.json").read_text())["years"]["2005"]["config"]
    copy = out / "_config" / name
    source = CONFIG_ROOT / "cps"
    expected = {
        p.relative_to(source): p.read_bytes() for p in source.rglob("*") if p.is_file()
    }
    assert Path("pipeline.yaml") in expected
    assert {
        p.relative_to(copy): p.read_bytes() for p in copy.rglob("*") if p.is_file()
    } == expected


PIPELINE = """
name: research
known_input_columns: [YEAR, SERIAL, PERNUM, ASECWT]
validate_between_steps: true
steps:
  - name: survey_income_year
    type: FunctionStep
    function: src.cleaning.custom_functions.survey_and_income_year
    required_columns: [YEAR]
    produced_columns: [survey_year, income_year]
    params: {income_year_lag: 1}
  - name: weight
    type: FunctionStep
    function: src.cleaning.custom_functions.as_float
    inputs: {column: ASECWT}
    output: weight
  - name: valid_weight_filter
    type: BandFilter
    column: weight
    min_value: 0  # edited by the tests
"""


@pytest.fixture
def research_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Configs `one`, `two`, `bea` and `psid`, and bronze 2000 and 2005."""
    root = tmp_path / "config"
    for name in ("one", "two", "bea", "psid"):
        (root / name).mkdir(parents=True)
        (root / name / "pipeline.yaml").write_text(PIPELINE)
        (root / name / "source_profile.yaml").write_text("kind: ipums_cps_asec\n")
    (root / "crosswalks").mkdir()
    monkeypatch.setattr(clean_cps_silver.settings.paths, "root", tmp_path)
    monkeypatch.setattr(clean_cps_silver.settings, "cleaning_config_root", root)
    bronze = clean_cps_silver.settings.paths.ipums_bronze_dir("cps")
    bronze.mkdir(parents=True)
    for year in (2000, 2005):
        pl.DataFrame(
            {"YEAR": [year], "SERIAL": [1], "PERNUM": [1], "ASECWT": [100.0]}
        ).write_parquet(bronze / f"{year}.parquet")
    return root


def _run(*args: str) -> list[dict]:
    """Invoke the job; returns the mixed-versions warnings."""
    with structlog.testing.capture_logs() as logs:
        result = CliRunner().invoke(clean_cps_silver.main, list(args))
    assert result.exit_code == 0, result.output
    return [e for e in logs if e["event"] == "cps_silver_mixed_versions"]


def _years(out: Path) -> dict:
    return json.loads((out / "_RUN_REPORT.json").read_text())["years"]


def _files(folder: Path) -> dict[Path, bytes]:
    return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_two_configs_do_not_touch_each_others_folder(
    research_root: Path, tmp_path: Path
) -> None:
    assert _run("--config", "one") == []
    before = _files(tmp_path / "silver" / "one")

    assert _run("--config", "two") == []

    assert _files(tmp_path / "silver" / "one") == before
    assert (tmp_path / "silver" / "two" / "2000.parquet").exists()


def test_year_run_after_an_edit_keeps_both_copies_and_names_older_years(
    research_root: Path, tmp_path: Path
) -> None:
    pipeline = research_root / "one" / "pipeline.yaml"
    _run("--config", "one")
    out = tmp_path / "silver" / "one"
    old = _years(out)["2000"]["config"]

    pipeline.write_text(PIPELINE.replace("min_value: 0", "min_value: 1"))
    warnings = _run("--config", "one", "--year", "2005")

    assert [w["years"] for w in warnings] == [[2000]]
    new = _years(out)["2005"]["config"]
    assert _years(out)["2000"]["config"] == old != new
    assert (out / "_config" / old / "pipeline.yaml").read_text() == PIPELINE
    assert (out / "_config" / new / "pipeline.yaml").read_text() == pipeline.read_text()
    assert _run("--config", "one") == []


def test_report_entry_without_config_key_is_named(
    research_root: Path, tmp_path: Path
) -> None:
    _run("--config", "one")
    report_path = tmp_path / "silver" / "one" / "_RUN_REPORT.json"
    report = json.loads(report_path.read_text())
    del report["years"]["2000"]["config"]
    report_path.write_text(json.dumps(report))

    warnings = _run("--config", "one", "--year", "2005")

    assert [w["years"] for w in warnings] == [[2000]]


def test_copy_name_is_both_hashes_and_the_copy_is_refreshed(
    research_root: Path, tmp_path: Path
) -> None:
    _run("--config", "one")
    out = tmp_path / "silver" / "one"
    entry = _years(out)["2000"]
    assert entry["config"] == (
        f"{entry['pipeline_hash'][:12]}_{entry['context_hash'][:12]}"
    )
    # A comment changes neither hash: same folder, current text.
    edited = PIPELINE.replace("# edited by the tests", "# a new comment")
    (research_root / "one" / "pipeline.yaml").write_text(edited)

    assert _run("--config", "one") == []
    assert [p.name for p in (out / "_config").iterdir()] == [entry["config"]]
    assert (out / "_config" / entry["config"] / "pipeline.yaml").read_text() == edited


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("nope", "unknown config 'nope'; available: ['one', 'two']"),
        ("crosswalks", "unknown config 'crosswalks'; available: ['one', 'two']"),
        ("bea", "'bea' is refused"),
        (
            "psid",
            "config 'psid' is refused: it is a PSID research, run "
            "src.jobs.build_psid_panel --config psid",
        ),
        ("psid_b", "config 'psid_b' is refused"),
    ],
)
def test_bad_config_name_is_an_error(
    research_root: Path, tmp_path: Path, name: str, message: str
) -> None:
    result = CliRunner().invoke(clean_cps_silver.main, ["--config", name])

    assert result.exit_code != 0
    assert message in result.output
    assert not (tmp_path / "silver").exists()
