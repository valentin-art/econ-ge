import functools
import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path

import polars as pl
import pytest
import structlog
import yaml
from occupation_stub import CROSSWALKS

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext, DonorFrame
from src.cleaning.steps.function_step import FunctionStep
from src.cleaning.steps.registry import STEP_BUILDERS
from src.pipelines import cps_silver_pipeline, silver_changes
from src.pipelines.cps_silver_pipeline import _donor_columns, run_cps_silver_pipeline
from src.schemas.silver.cps_silver import column_descriptions

CONFIG_ROOT = Path(__file__).resolve().parents[3] / "config" / "cleaning"
CONFIG_DIR = CONFIG_ROOT / "cps"


def _bronze(year: int, ages: list[int], popstat: list[int]) -> pl.DataFrame:
    n = len(ages)
    return pl.DataFrame(
        {
            "YEAR": [year] * n,
            "SERIAL": list(range(1, n + 1)),
            "PERNUM": [1] * n,
            "HSEQ": list(range(1, n + 1)),
            "AGE": ages,
            "POPSTAT": popstat,
            "ASECWT": [100.0] * n,
            "INCWAGE": [20000 + i for i in range(n)],
            "INCLONGJ": [0.0] * n,
            "OINCWAGE": [0.0] * n,
            "SRCEARN": [1] * n,
            "SEX": [1, 2, 1, 2][:n],
            "CLASSWLY": [22, 14, 25, 0][:n],
            "EDUC": [73, 111, 10, 81][:n],
            "RACE": [100, 200, 651, 100][:n],
            "UHRSWORKLY": [40, 999, 99, 0][:n],
            "WKSWORK1": [52, 0, 53, 10][:n],
            "WKSWORK2": [6, 3, 9, 4][:n],
            "EMPSTAT": [10, 36, 0, 22][:n],
            "AHRSWORKT": [40, 0, 99, 20][:n],
            "FULLPART": [1, 2, 9, 0][:n],
            "OCC": [1] * n,
            "OCCLY": [1] * n,
        }
    )


@pytest.fixture
def bronze_dir(tmp_path: Path) -> Path:
    d = tmp_path / "bronze"
    d.mkdir()
    # 2000: age 16 and POPSTAT 2 fall outside the universe -> 2 of 4 kept.
    _bronze(2000, [30, 16, 40, 50], [1, 1, 2, 1]).write_parquet(d / "2000.parquet")
    # 2005: all 3 rows kept, age 95 topcoded to 90.
    _bronze(2005, [25, 95, 60], [1, 1, 1]).write_parquet(d / "2005.parquet")
    return d


def test_one_file_per_year_with_universe_and_columns(
    bronze_dir: Path, tmp_path: Path
) -> None:
    out = tmp_path / "silver"
    result = run_cps_silver_pipeline(
        bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS
    )

    assert sorted(p.name for p in out.glob("*.parquet")) == [
        "2000.parquet",
        "2005.parquet",
    ]
    assert result.rows == {2000: 2, 2005: 3}
    df = pl.read_parquet(out / "2005.parquet")
    assert df["survey_year"].unique().to_list() == [2005]
    assert "age" in df.columns and "AGE" not in df.columns
    assert "AGE_SRC" in df.columns
    assert sorted(df["age"].to_list()) == [25, 60, 90]
    assert df["INCWAGE"].to_list() == [20000, 20001, 20002]
    assert "wage_annual_nom" in df.columns
    # EDUC 73, 111, 10 in 2005 -> high school, bachelor's, less than high school.
    assert df["educ_group"].to_list() == [2, 4, 1]
    assert df["educ_group"].dtype == pl.Int8
    assert df["educ_scheme"].to_list() == ["cps_educ_educ5"] * 3
    assert df["_prov_education_bridge_missing"].to_list() == [False] * 3
    # RACE 100, 200, 651 in 2005 -> white, black, other.
    assert df["race3"].to_list() == [1, 2, 3]
    assert df["race3"].dtype == pl.Int8
    assert df["_prov_race_bridge_missing"].to_list() == [False] * 3
    # EDUC 73 (male, white), 111 (female, black), 10 (male, other): cps_exper_post92.do.
    assert df["educ_years"].to_list() == [11.99, 16.04, 3.24]
    assert df["_prov_schooling_years_missing"].to_list() == [False] * 3
    # Ages 25, 90 (topcoded from 95), 60: min(age - educ_years - 7, age - 17).
    # 25-11.99-7=6.01 (<8); 90-16.04-7=66.96 (<73); 60-3.24-7=49.76 but 60-17=43 binds.
    assert df["pexp"].dtype == pl.Float64
    assert df["pexp"].to_list() == pytest.approx([6.01, 66.96, 43.0])


@pytest.mark.parametrize(
    "crosswalk, group", [("cps_educ_educ4", 4), ("cps_educ_educ5", 5)]
)
def test_crosswalk_key_sets_the_groups_and_the_scheme(
    tmp_path: Path, crosswalk: str, group: int
) -> None:
    config = tmp_path / "config"
    shutil.copytree(CONFIG_DIR, config)
    pipeline = yaml.safe_load((config / "pipeline.yaml").read_text())
    step = next(s for s in pipeline["steps"] if s["name"] == "education_bridge")
    step["crosswalk_key"] = crosswalk
    (config / "pipeline.yaml").write_text(yaml.safe_dump(pipeline, sort_keys=False))
    bronze = tmp_path / "bronze"
    bronze.mkdir()
    # 123 = master's degree.
    df = _bronze(2005, [30], [1]).with_columns(EDUC=pl.lit(123))
    df.write_parquet(bronze / "2005.parquet")
    out = tmp_path / "silver"

    run_cps_silver_pipeline(bronze, config, out, crosswalks_dir=CROSSWALKS)

    silver = pl.read_parquet(out / "2005.parquet")
    assert silver.select("educ_group", "educ_scheme").rows() == [(group, crosswalk)]


def test_hours_and_weeks_are_range_checked_not_filtered(
    bronze_dir: Path, tmp_path: Path
) -> None:
    out = tmp_path / "silver"
    run_cps_silver_pipeline(bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS)

    # 2005 rows (ages 25, 95, 60): hours 40, 999 (NIU), 99 (topcoded to 98);
    # weeks 52, 0 (a value), 53 (out of bounds).
    df = pl.read_parquet(out / "2005.parquet").sort("UHRSWORKLY")
    assert df["usual_hours"].to_list() == [40.0, 98.0, None]
    assert df["usual_hours"].dtype == pl.Float64
    assert df["_prov_usual_hours_missing"].to_list() == [False, False, True]
    assert df["_prov_usual_hours_out_of_bounds"].to_list() == [False, False, False]
    assert df["UHRSWORKLY"].to_list() == [40, 99, 999]
    df = df.sort("WKSWORK1")
    assert df["weeks_worked"].to_list() == [0.0, 52.0, None]
    assert df["_prov_weeks_worked_out_of_bounds"].to_list() == [False, False, True]
    assert df["_prov_weeks_worked_missing"].to_list() == [False, False, False]


def test_ftfy_flags_from_real_config(bronze_dir: Path, tmp_path: Path) -> None:
    # D-49. 2005 rows (ages 25, 95, 60): WKSWORK2 6, 3, 9 -> True, False, null;
    # hours 40, 999 (null), 99 (topcoded to 98) -> True, null, True;
    # FULLPART 1, 2, 9 -> True, False, null.
    out = tmp_path / "silver"
    run_cps_silver_pipeline(bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS)

    df = pl.read_parquet(out / "2005.parquet").sort("WKSWORK2", descending=True)
    assert df["full_year"].to_list() == [None, True, False]
    assert df["full_time"].to_list() == [True, True, None]
    assert df["full_time_self"].to_list() == [None, True, False]
    for col in ("full_year", "full_time", "full_time_self"):
        assert df[col].dtype == pl.Boolean
    steps = json.loads((out / "_RUN_REPORT.json").read_text())["years"]["2005"]["steps"]
    step = next(s for s in steps if s["step_name"] == "full_time_self")
    assert step["warnings"] == []


def test_nilf_flag_from_empstat(bronze_dir: Path, tmp_path: Path) -> None:
    # D-53. 2005 rows (ages 25, 95, 60): EMPSTAT 10, 36, 0 -> False, True, null.
    # 2000 keeps rows 0 and 3: EMPSTAT 10, 22 -> False, False.
    out = tmp_path / "silver"
    run_cps_silver_pipeline(bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS)

    df = pl.read_parquet(out / "2005.parquet").sort("EMPSTAT", descending=True)
    assert df["nilf"].to_list() == [True, False, None]
    assert df["nilf"].dtype == pl.Boolean
    assert pl.read_parquet(out / "2000.parquet")["nilf"].to_list() == [False, False]


def test_sidecar_counts_drops_and_hashes(bronze_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "silver"
    result = run_cps_silver_pipeline(
        bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS
    )

    report = json.loads((out / "_RUN_REPORT.json").read_text())
    context = CleaningContext.from_config(
        CONFIG_DIR,
        source="ipums_cps_asec",
        crosswalks_dir=CROSSWALKS,
        crosswalk_names=[
            "cps_educ_educ5",
            "cps_educ_years",
            "cps_occ1990dd",
            "cps_occ_coarse_group",
            "cps_occly_coarse_group",
            "occ1990dd_group",
            "cps_race_race3",
        ],
    )
    pipeline = Pipeline.from_config(CONFIG_DIR / "pipeline.yaml", STEP_BUILDERS)
    assert "context_hash" not in report and "pipeline_hash" not in report
    for entry in report["years"].values():
        assert entry["context_hash"] == context.compute_hash() == result.context_hash
        assert entry["pipeline_hash"] == pipeline.compute_hash() == result.pipeline_hash
    steps = report["years"]["2000"]["steps"]
    dropped = {s["step_name"]: s["n_in"] - s["n_out"] for s in steps}
    assert dropped["age_band_filter"] == 1
    assert dropped["civilian_filter"] == 1
    assert report["years"]["2000"]["rows_out"] == 2
    expected = hashlib.sha256((bronze_dir / "2005.parquet").read_bytes()).hexdigest()
    assert report["years"]["2005"]["bronze_sha256"] == expected
    assert (out / "cps_silver_columns.json").exists()


def test_wage_allocation_branches_differ_by_year_and_absent_column_is_null(
    bronze_dir: Path, tmp_path: Path
) -> None:
    # 2000 gets allocation flags; 2005 has none. Kept 2000 rows (ages 30, 50):
    # codes 0, 2. The silver flag comes from the components there (D-66).
    _bronze(2000, [30, 16, 40, 50], [1, 1, 2, 1]).with_columns(
        QINCWAGE=pl.Series([0, 0, 0, 2]),
        QINCLONG=pl.Series([0, 0, 0, 2]),
        QOINCWAGE=pl.lit(0),
    ).write_parquet(bronze_dir / "2000.parquet")
    out = tmp_path / "silver"
    run_cps_silver_pipeline(bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS)

    years = json.loads((out / "_RUN_REPORT.json").read_text())["years"]

    def branches(year: str) -> dict[str, int]:
        steps = years[year]["steps"]
        return next(s for s in steps if s["step_name"] == "wage_allocation")[
            "branches_taken"
        ]

    assert branches("2000")["not_allocated"] == 1
    assert branches("2000")["allocated"] == 1
    assert branches("2000")["flag_column_absent"] == 0
    assert branches("2005")["flag_column_absent"] == 3
    flag = "_prov_wage_allocation_allocated"
    assert sorted(pl.read_parquet(out / "2000.parquet")[flag].to_list()) == [
        False,
        True,
    ]
    assert pl.read_parquet(out / "2005.parquet")[flag].null_count() == 3


@pytest.mark.parametrize(
    ("column", "step_name"),
    [
        ("QWKSWORK", "weeks_allocation"),
        ("QUHRSWORKLY", "hours_allocation"),
    ],
)
def test_weeks_and_hours_allocation_flags_from_real_config(
    bronze_dir: Path, tmp_path: Path, column: str, step_name: str
) -> None:
    flag = f"_prov_{step_name}_allocated"
    # D-50: 1 allocated, 0 not, 7 in neither list -> null with a warning.
    # Kept 2005 rows (ages 25, 95, 60) carry codes 1, 0, 7; 2000 has no column.
    _bronze(2005, [25, 95, 60], [1, 1, 1]).with_columns(
        pl.Series(column, [1, 0, 7])
    ).write_parquet(bronze_dir / "2005.parquet")
    out = tmp_path / "silver"
    run_cps_silver_pipeline(bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS)

    df = pl.read_parquet(out / "2005.parquet").sort(column)
    assert df[flag].to_list() == [False, True, None]
    assert pl.read_parquet(out / "2000.parquet")[flag].null_count() == 2
    steps = json.loads((out / "_RUN_REPORT.json").read_text())["years"]["2005"]["steps"]
    step = next(s for s in steps if s["step_name"] == step_name)
    assert step["branches_taken"]["unknown_code"] == 1
    assert any(column in w for w in step["warnings"])


def test_report_keeps_per_year_hashes_across_runs(
    bronze_dir: Path, tmp_path: Path
) -> None:
    out = tmp_path / "silver"
    first = run_cps_silver_pipeline(
        bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS
    )
    before = json.loads((out / "_RUN_REPORT.json").read_text())["years"]
    # New 2005 bronze: 2 rows instead of 3.
    _bronze(2005, [33, 44], [1, 1]).write_parquet(bronze_dir / "2005.parquet")
    run_cps_silver_pipeline(
        bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[2005]
    )

    years = json.loads((out / "_RUN_REPORT.json").read_text())["years"]
    assert sorted(years) == ["2000", "2005"]
    assert years["2000"] == before["2000"]
    new_sha = hashlib.sha256((bronze_dir / "2005.parquet").read_bytes()).hexdigest()
    assert years["2005"]["bronze_sha256"] == new_sha != before["2005"]["bronze_sha256"]
    assert (before["2005"]["rows_out"], years["2005"]["rows_out"]) == (3, 2)
    for entry in years.values():
        assert entry["context_hash"] == first.context_hash
        assert entry["pipeline_hash"] == first.pipeline_hash


def test_failure_in_second_year_keeps_first_year_entry(
    bronze_dir: Path, tmp_path: Path
) -> None:
    _bronze(1999, [30], [1]).write_parquet(bronze_dir / "2001.parquet")
    out = tmp_path / "silver"
    with pytest.raises(ValueError, match="2001.parquet"):
        run_cps_silver_pipeline(
            bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[2000, 2001]
        )

    years = json.loads((out / "_RUN_REPORT.json").read_text())["years"]
    assert list(years) == ["2000"]
    assert "pipeline_hash" in years["2000"]


def test_null_year_raises_value_error_naming_file(
    bronze_dir: Path, tmp_path: Path
) -> None:
    df = _bronze(2000, [30, 40], [1, 1]).with_columns(YEAR=pl.Series([2000, None]))
    df.write_parquet(bronze_dir / "2002.parquet")
    with pytest.raises(ValueError, match="2002.parquet"):
        run_cps_silver_pipeline(
            bronze_dir,
            CONFIG_DIR,
            tmp_path / "silver",
            crosswalks_dir=CROSSWALKS,
            years=[2002],
        )


def test_stray_files_in_bronze_dir_are_ignored(
    bronze_dir: Path, tmp_path: Path
) -> None:
    (bronze_dir / "notes.parquet").write_bytes(b"")
    result = run_cps_silver_pipeline(
        bronze_dir, CONFIG_DIR, tmp_path / "silver", crosswalks_dir=CROSSWALKS
    )
    assert sorted(result.paths) == [2000, 2005]


def test_years_selects_only_requested(bronze_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "silver"
    run_cps_silver_pipeline(
        bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[2005]
    )
    assert [p.name for p in out.glob("*.parquet")] == ["2005.parquet"]


def test_year_mismatch_with_file_name_raises(bronze_dir: Path, tmp_path: Path) -> None:
    _bronze(1999, [30], [1]).write_parquet(bronze_dir / "2001.parquet")
    with pytest.raises(ValueError, match="2001.parquet"):
        run_cps_silver_pipeline(
            bronze_dir,
            CONFIG_DIR,
            tmp_path / "silver",
            crosswalks_dir=CROSSWALKS,
            years=[2001],
        )


def test_missing_requested_year_raises(bronze_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "s"
    with pytest.raises(FileNotFoundError):
        run_cps_silver_pipeline(
            bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[2000, 2003]
        )
    assert not out.exists()  # raised before any year was processed


@pytest.fixture
def donor_bronze_dir(bronze_dir: Path) -> Path:
    for year in (1970, 1976, 1977, 1978):
        _bronze(year, [30, 40], [1, 1]).write_parquet(bronze_dir / f"{year}.parquet")
    return bronze_dir


def _build_donors(bronze: Path, out: Path) -> None:
    run_cps_silver_pipeline(
        bronze, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[1976, 1977, 1978]
    )


def test_pre1976_builds_after_1976_with_donor_context(
    donor_bronze_dir: Path, tmp_path: Path
) -> None:
    out = tmp_path / "silver"
    result = run_cps_silver_pipeline(
        donor_bronze_dir,
        CONFIG_DIR,
        out,
        crosswalks_dir=CROSSWALKS,
        years=[1970, 1976, 1977, 1978],
    )
    assert list(result.paths) == [1976, 1977, 1978, 1970]
    years = json.loads((out / "_RUN_REPORT.json").read_text())["years"]
    assert years["1970"]["context_hash"] == result.pre1976_context_hash
    assert result.pre1976_context_hash != result.context_hash
    assert years["1976"]["context_hash"] == result.context_hash


def test_without_pre1976_year_no_donor_context(
    donor_bronze_dir: Path, tmp_path: Path
) -> None:
    result = run_cps_silver_pipeline(
        donor_bronze_dir,
        CONFIG_DIR,
        tmp_path / "silver",
        crosswalks_dir=CROSSWALKS,
        years=[2000],
    )
    assert result.pre1976_context_hash is None


def test_pre1976_year_sees_donors_in_its_context(
    donor_bronze_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Pipeline.apply
    seen: dict[int, list[str]] = {}

    def spy(self, df, context):
        seen[df["YEAR"][0]] = sorted(context.donors)
        return original(self, df, context)

    monkeypatch.setattr(Pipeline, "apply", spy)
    run_cps_silver_pipeline(
        donor_bronze_dir,
        CONFIG_DIR,
        tmp_path / "silver",
        crosswalks_dir=CROSSWALKS,
        years=[1970, 1976, 1977, 1978],
    )
    assert seen[1970] == ["cps_1976_78"]
    assert seen[1976] == []


def test_pre1976_with_missing_donors_raises_naming_each_year(
    donor_bronze_dir: Path, tmp_path: Path
) -> None:
    out = tmp_path / "silver"
    _build_donors(donor_bronze_dir, out)
    (out / "1977.parquet").unlink()
    with pytest.raises(ValueError, match="1977: missing") as exc:
        run_cps_silver_pipeline(
            donor_bronze_dir,
            CONFIG_DIR,
            out,
            crosswalks_dir=CROSSWALKS,
            years=[1970],
        )
    assert str(exc.value).count("--with-donors") == 1
    assert "clean_cps_silver --year 1970 --with-donors" in str(exc.value)
    assert "1976: " not in str(exc.value)


def test_pre1976_without_report_entry_is_missing(
    donor_bronze_dir: Path, tmp_path: Path
) -> None:
    with pytest.raises(
        ValueError, match=r"(?s)1976: missing.*1977: missing.*1978: missing"
    ):
        run_cps_silver_pipeline(
            donor_bronze_dir,
            CONFIG_DIR,
            tmp_path / "silver",
            crosswalks_dir=CROSSWALKS,
            years=[1970],
        )


@pytest.mark.parametrize("field", ["pipeline_hash", "context_hash", "bronze_sha256"])
def test_pre1976_with_stale_donor_hash_raises(
    donor_bronze_dir: Path, tmp_path: Path, field: str
) -> None:
    out = tmp_path / "silver"
    _build_donors(donor_bronze_dir, out)
    report = json.loads((out / "_RUN_REPORT.json").read_text())
    report["years"]["1978"][field] = "0" * 64  # pragma: allowlist secret
    (out / "_RUN_REPORT.json").write_text(json.dumps(report))
    with pytest.raises(ValueError, match=rf"1978: stale \({field} differ\)"):
        run_cps_silver_pipeline(
            donor_bronze_dir,
            CONFIG_DIR,
            out,
            crosswalks_dir=CROSSWALKS,
            years=[1970],
        )


def test_current_donors_pass_and_with_donors_rebuilds_them(
    donor_bronze_dir: Path, tmp_path: Path
) -> None:
    out = tmp_path / "silver"
    _build_donors(donor_bronze_dir, out)
    ok = run_cps_silver_pipeline(
        donor_bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[1970]
    )
    assert list(ok.paths) == [1970]

    fresh = tmp_path / "fresh"
    result = run_cps_silver_pipeline(
        donor_bronze_dir,
        CONFIG_DIR,
        fresh,
        crosswalks_dir=CROSSWALKS,
        years=[1970],
        with_donors=True,
    )
    assert list(result.paths) == [1976, 1977, 1978, 1970]


def test_pre1976_fits_go_to_their_own_file(
    donor_bronze_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Pipeline.apply

    def with_fits(self, df, context):
        out, report = original(self, df, context)
        first = report.steps[0]
        steps = [replace(first, fits={"b": [1.5]}), *report.steps[1:]]
        return out, replace(report, steps=steps)

    monkeypatch.setattr(Pipeline, "apply", with_fits)
    out = tmp_path / "silver"
    _build_donors(donor_bronze_dir, out)
    result = run_cps_silver_pipeline(
        donor_bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[1970]
    )
    fits = json.loads((out / "_PRE1976_FITS.json").read_text())["years"]
    assert list(fits) == ["1970"]
    entry = fits["1970"]
    assert entry["context_hash"] == result.pre1976_context_hash
    assert entry["pipeline_hash"] == result.pipeline_hash
    assert sorted(entry["donors_sha256"]) == ["1976", "1977", "1978"]
    sha_1977 = hashlib.sha256((out / "1977.parquet").read_bytes()).hexdigest()
    assert entry["donors_sha256"]["1977"] == sha_1977
    assert sorted(entry["steps"]) == [
        "age_band_filter",
        "hours_bridge",
        "weeks_bridge",
    ]
    assert entry["steps"]["age_band_filter"] == {"b": [1.5]}
    # From 1976 the fits are in the year's own record, and only where a step has some.
    report = json.loads((out / "_RUN_REPORT.json").read_text())["years"]
    recorded = {
        year: [s["fits"] for s in record["steps"] if "fits" in s]
        for year, record in report.items()
    }
    assert recorded == {
        "1970": [],
        "1976": [{"b": [1.5]}],
        "1977": [{"b": [1.5]}],
        "1978": [{"b": [1.5]}],
    }

    # A second year merges with the first.
    _bronze(1971, [30], [1]).write_parquet(donor_bronze_dir / "1971.parquet")
    run_cps_silver_pipeline(
        donor_bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[1971]
    )
    fits = json.loads((out / "_PRE1976_FITS.json").read_text())["years"]
    assert list(fits) == ["1970", "1971"]


def test_pre1976_weeks_are_the_donor_cell_mean(
    bronze_dir: Path, tmp_path: Path
) -> None:
    # Donor cell (sex 1, race3 1, WKSWORK2 2): weeks 14, 20, 20 -> mean 54 / 3 = 18.
    for year, weeks in ((1976, 14), (1977, 20), (1978, 20)):
        _bronze(year, [30], [1]).with_columns(
            pl.lit(2).alias("WKSWORK2"), pl.lit(weeks).alias("WKSWORK1")
        ).write_parquet(bronze_dir / f"{year}.parquet")
    _bronze(1970, [30], [1]).with_columns(pl.lit(2).alias("WKSWORK2")).write_parquet(
        bronze_dir / "1970.parquet"
    )
    out = tmp_path / "silver"
    run_cps_silver_pipeline(
        bronze_dir,
        CONFIG_DIR,
        out,
        crosswalks_dir=CROSSWALKS,
        years=[1970, 1976, 1977, 1978],
    )
    old = pl.read_parquet(out / "1970.parquet")
    assert old["weeks_worked"].to_list() == [18.0]
    assert old["_prov_weeks_bridge_imputed"].to_list() == [True]
    new = pl.read_parquet(out / "1977.parquet")
    assert new["weeks_worked"].to_list() == [20.0]
    assert new["_prov_weeks_bridge_imputed"].to_list() == [False]


def test_pre1976_row_gets_bridged_weeks_and_regression_hours(
    bronze_dir: Path, tmp_path: Path
) -> None:
    # Donors (sex 1, race3 1, WKSWORK2 2, AHRSWORKT 40, FULLPART 1, EMPSTAT 10):
    # weeks 14, 20, 20 -> 18; hours 40, 44, 48 with weights 1, 1, 2 ->
    # (40 + 44 + 96) / 4 = 45. All donors share one design cell, so the fit is the
    # constant and the 1970 row gets the weighted mean.
    for year, weeks, hours, weight in (
        (1976, 14, 40, 100.0),
        (1977, 20, 44, 100.0),
        (1978, 20, 48, 200.0),
    ):
        _bronze(year, [30], [1]).with_columns(
            pl.lit(2).alias("WKSWORK2"),
            pl.lit(weeks).alias("WKSWORK1"),
            pl.lit(hours).alias("UHRSWORKLY"),
            pl.lit(weight).alias("ASECWT"),
            pl.lit(1).alias("FULLPART"),
        ).write_parquet(bronze_dir / f"{year}.parquet")
    _bronze(1970, [30], [1]).with_columns(
        pl.lit(2).alias("WKSWORK2"), pl.lit(1).alias("FULLPART")
    ).write_parquet(bronze_dir / "1970.parquet")
    out = tmp_path / "silver"
    run_cps_silver_pipeline(
        bronze_dir,
        CONFIG_DIR,
        out,
        crosswalks_dir=CROSSWALKS,
        years=[1970, 1976, 1977, 1978],
    )
    old = pl.read_parquet(out / "1970.parquet")
    assert old["weeks_worked"].to_list() == [18.0]
    assert old["usual_hours"].to_list() == [45.0]
    assert old["_prov_hours_bridge_imputed"].to_list() == [True]
    assert old["full_time"].to_list() == [None]  # 45 >= 35, but imputed
    assert old["full_time_self"].to_list() == [True]
    assert old["wgt_hrs_ft"].to_list() == [4500.0]  # weight 100 * 45
    new = pl.read_parquet(out / "1977.parquet")
    assert new["usual_hours"].to_list() == [44.0]
    assert new["_prov_hours_bridge_imputed"].to_list() == [False]
    assert new["full_time"].to_list() == [True]


def test_km_donor_columns_are_what_the_donor_steps_require(
    donor_bronze_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Pipeline.apply
    seen: list[list[str]] = []

    def spy(self, df, context):
        seen.extend(sorted(d.frame.columns) for d in context.donors.values())
        return original(self, df, context)

    monkeypatch.setattr(Pipeline, "apply", spy)
    run_cps_silver_pipeline(
        donor_bronze_dir,
        CONFIG_DIR,
        tmp_path / "silver",
        crosswalks_dir=CROSSWALKS,
        years=[1970],
        with_donors=True,
    )

    # What bridge_weeks_aa_cell_means and impute_hours_aa_regression read (D-53).
    assert seen == [
        sorted(
            [
                "survey_year",
                "sex",
                "race3",
                "WKSWORK2",
                "weeks_worked",
                "usual_hours",
                "AHRSWORKT",
                "full_time_self",
                "nilf",
                "weight",
            ]
        )
    ]


def test_donor_columns_are_the_union_over_the_steps_with_a_donor_key() -> None:
    def step(name: str, column: str, **params: str) -> FunctionStep:
        fn = functools.partial(lambda df, context, **kw: df, **params)
        return FunctionStep(name, fn, frozenset({column}), frozenset())

    pipeline = Pipeline(
        [
            step("first", "x", donor_key="k"),
            step("second", "y", donor_key="k"),
            step("no_donors", "z"),
        ],
        name="p",
    )

    assert _donor_columns(pipeline) == ["x", "y"]


def test_context_hash_follows_only_the_crosswalks_the_pipeline_names(
    bronze_dir: Path, tmp_path: Path
) -> None:
    crosswalks = tmp_path / "crosswalks"
    shutil.copytree(CROSSWALKS, crosswalks)

    def context_hash() -> str:
        return run_cps_silver_pipeline(
            bronze_dir,
            CONFIG_DIR,
            tmp_path / "silver",
            crosswalks_dir=crosswalks,
            years=[2000],
        ).context_hash

    before = context_hash()
    (crosswalks / "health_codes.csv").write_text("code,group\n1,1\n")
    assert context_hash() == before

    race = crosswalks / "cps_race_race3.csv"
    race.write_text(race.read_text().replace("White", "white"))
    assert context_hash() != before


def test_unknown_crosswalk_key_lists_the_folder(
    bronze_dir: Path, tmp_path: Path
) -> None:
    crosswalks = tmp_path / "crosswalks"
    shutil.copytree(CROSSWALKS, crosswalks)
    (crosswalks / "cps_race_race3.csv").unlink()

    with pytest.raises(
        ValueError,
        match=r"no crosswalk named \['cps_race_race3'\].*available.*cps_educ_years",
    ):
        run_cps_silver_pipeline(
            bronze_dir, CONFIG_DIR, tmp_path / "silver", crosswalks_dir=crosswalks
        )


def _config_with_samples(tmp_path: Path, years: list[int]) -> Path:
    config = tmp_path / "config"
    shutil.copytree(CONFIG_DIR, config)
    (config / "extract.yaml").write_text(
        yaml.safe_dump(
            {
                "collection": "cps",
                "samples": [f"cps{year}_03s" for year in years],
                "variables": ["AGE"],
            }
        )
    )
    return config


def test_without_years_only_the_samples_of_extract_yaml_are_cleaned(
    bronze_dir: Path, tmp_path: Path
) -> None:
    # Bronze has 2000 and 2005; the config asks for 2005 and 2007.
    config = _config_with_samples(tmp_path, [2005, 2007])

    with structlog.testing.capture_logs() as logs:
        result = run_cps_silver_pipeline(
            bronze_dir, config, tmp_path / "silver", crosswalks_dir=CROSSWALKS
        )

    assert list(result.paths) == [2005]
    missing = [e for e in logs if e["event"] == "cps_silver_years_without_bronze"]
    assert [(e["log_level"], e["years"]) for e in missing] == [("warning", [2007])]

    # An explicit year need not be in extract.yaml.
    explicit = run_cps_silver_pipeline(
        bronze_dir,
        config,
        tmp_path / "other",
        crosswalks_dir=CROSSWALKS,
        years=[2000],
    )
    assert list(explicit.paths) == [2000]


def test_without_extract_yaml_every_bronze_year_is_cleaned(
    bronze_dir: Path, tmp_path: Path
) -> None:
    config = tmp_path / "config"
    shutil.copytree(CONFIG_DIR, config)
    (config / "extract.yaml").unlink()

    result = run_cps_silver_pipeline(
        bronze_dir, config, tmp_path / "silver", crosswalks_dir=CROSSWALKS
    )

    assert list(result.paths) == [2000, 2005]


def test_with_donors_adds_them_to_the_years_of_extract_yaml(
    donor_bronze_dir: Path, tmp_path: Path
) -> None:
    config = _config_with_samples(tmp_path, [1970])

    result = run_cps_silver_pipeline(
        donor_bronze_dir,
        config,
        tmp_path / "silver",
        crosswalks_dir=CROSSWALKS,
        with_donors=True,
    )

    assert list(result.paths) == [1976, 1977, 1978, 1970]


HEALTH_PIPELINE = """
name: health
known_input_columns: [YEAR, SERIAL, PERNUM, ASECWT, HEALTH]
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
    min_value: 0
  - name: good_health
    type: MembershipFlag
    column: HEALTH
    true_values: [1, 2, 3]
    false_values: [4, 5]
    missing_values: [9]
    output_column: good_health
"""


def test_a_config_that_is_not_katz_murphy_runs(tmp_path: Path) -> None:
    config = tmp_path / "health"
    config.mkdir()
    (config / "source_profile.yaml").write_text("kind: ipums_cps_asec\n")
    (config / "pipeline.yaml").write_text(HEALTH_PIPELINE)
    bronze = tmp_path / "bronze"
    bronze.mkdir()
    for year in (1970, 2010):
        pl.DataFrame(
            {
                "YEAR": [year] * 4,
                "SERIAL": [1, 2, 3, 4],
                "PERNUM": [1] * 4,
                "ASECWT": [100.0, -1.0, 50.0, 25.0],
                "HEALTH": [1, 2, 4, 9],
            }
        ).write_parquet(bronze / f"{year}.parquet")
    out = tmp_path / "silver"

    # A pre-1976 year without donor steps needs no donors, even with `with_donors`.
    result = run_cps_silver_pipeline(
        bronze,
        config,
        out,
        crosswalks_dir=CROSSWALKS,
        years=[1970],
        with_donors=True,
    )
    assert list(result.paths) == [1970]
    assert result.pre1976_context_hash is None

    result = run_cps_silver_pipeline(bronze, config, out, crosswalks_dir=CROSSWALKS)

    assert result.rows == {1970: 3, 2010: 3}
    assert not (out / "_PRE1976_FITS.json").exists()
    report = json.loads((out / "_RUN_REPORT.json").read_text())["years"]
    for year in (1970, 2010):
        silver = pl.read_parquet(out / f"{year}.parquet")
        assert silver["survey_year"].to_list() == [year] * 3
        assert silver["weight"].to_list() == [100.0, 50.0, 25.0]
        assert silver["good_health"].to_list() == [True, False, None]
        assert report[str(year)]["context_hash"] == result.context_hash
        dropped = {
            s["step_name"]: sum(s["dropped_reason_counts"].values())
            for s in report[str(year)]["steps"]
        }
        assert dropped["valid_weight_filter"] == 1


def test_columns_file_holds_written_schema_columns_only(
    bronze_dir: Path, tmp_path: Path
) -> None:
    config = tmp_path / "health"
    config.mkdir()
    (config / "source_profile.yaml").write_text("kind: ipums_cps_asec\n")
    (config / "pipeline.yaml").write_text(HEALTH_PIPELINE)
    bronze = tmp_path / "health_bronze"
    bronze.mkdir()
    pl.DataFrame(
        {
            "YEAR": [2010],
            "SERIAL": [1],
            "PERNUM": [1],
            "ASECWT": [100.0],
            "HEALTH": [1],
        }
    ).write_parquet(bronze / "2010.parquet")
    out = tmp_path / "silver"

    run_cps_silver_pipeline(bronze, config, out, crosswalks_dir=CROSSWALKS)

    columns = json.loads((out / "cps_silver_columns.json").read_text())
    assert columns["weight"] == column_descriptions()["weight"]
    assert "pexp" not in columns  # in the schema, not written
    assert "good_health" not in columns  # written, not in the schema

    # A year of an earlier run still counts as written data.
    run_cps_silver_pipeline(
        bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[2005]
    )
    run_cps_silver_pipeline(bronze, config, out, crosswalks_dir=CROSSWALKS)

    columns = json.loads((out / "cps_silver_columns.json").read_text())
    assert columns["pexp"] == column_descriptions()["pexp"]


def test_donor_hint_names_the_config_folder(
    donor_bronze_dir: Path, tmp_path: Path
) -> None:
    config = shutil.copytree(CONFIG_DIR, tmp_path / "mine")

    with pytest.raises(ValueError, match="--with-donors --config mine"):
        run_cps_silver_pipeline(
            donor_bronze_dir,
            config,
            tmp_path / "silver",
            crosswalks_dir=CROSSWALKS,
            years=[1970],
        )


def _edit_deflator(config: Path) -> None:
    path = config / "deflators" / "cpi.yaml"
    deflator = yaml.safe_load(path.read_text())
    deflator["values"][1999] *= 2
    path.write_text(yaml.safe_dump(deflator))


@pytest.fixture
def fresh_loggers(monkeypatch: pytest.MonkeyPatch) -> None:
    # An earlier job test may have cached the loggers, which blinds capture_logs.
    structlog.reset_defaults()
    for module in (silver_changes, cps_silver_pipeline):
        monkeypatch.setattr(module, "log", structlog.get_logger())


@pytest.mark.usefixtures("fresh_loggers")
def test_failed_rebuild_still_warns_about_the_years_it_replaced(
    bronze_dir: Path, tmp_path: Path
) -> None:
    config = tmp_path / "cps"
    shutil.copytree(CONFIG_DIR, config)
    out = tmp_path / "silver"
    run_cps_silver_pipeline(bronze_dir, config, out, crosswalks_dir=CROSSWALKS)
    # 2000 loses a row and the config changes; 2005 then fails on its YEAR values.
    _bronze(2000, [30], [1]).write_parquet(bronze_dir / "2000.parquet")
    _edit_deflator(config)
    _bronze(2004, [25], [1]).write_parquet(bronze_dir / "2005.parquet")
    # 2005 is not reached, so what an earlier run recorded for it is not repeated.
    report = json.loads((out / "_RUN_REPORT.json").read_text())
    report["years"]["2005"]["changes"] = {"rows": {"old": 9, "new": 3}}
    (out / "_RUN_REPORT.json").write_text(json.dumps(report))

    with structlog.testing.capture_logs() as logs:
        with pytest.raises(ValueError, match="2005.parquet"):
            run_cps_silver_pipeline(
                bronze_dir, config, out, crosswalks_dir=CROSSWALKS, years=[2000, 2005]
            )

    warnings = {e["event"]: e for e in logs if e["log_level"] == "warning"}
    assert warnings["cps_silver_values_changed"]["rows_changed"] == [2000]
    assert warnings["cps_silver_mixed_versions"]["years"] == [2005]


def test_pre1976_context_ignores_a_config_edit_during_the_run(
    donor_bronze_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "cps"
    shutil.copytree(CONFIG_DIR, config)
    original = Pipeline.apply

    def apply_then_edit(self, df, context):
        result = original(self, df, context)
        if df["YEAR"][0] == 1978:
            _edit_deflator(config)
        return result

    monkeypatch.setattr(Pipeline, "apply", apply_then_edit)
    out = tmp_path / "silver"
    result = run_cps_silver_pipeline(
        donor_bronze_dir,
        config,
        out,
        crosswalks_dir=CROSSWALKS,
        years=[1970, 1976, 1977, 1978],
    )

    pipeline = Pipeline.from_config(CONFIG_DIR / "pipeline.yaml", STEP_BUILDERS)
    donors = DonorFrame(
        frame=pl.DataFrame(),
        sha256={
            y: hashlib.sha256((out / f"{y}.parquet").read_bytes()).hexdigest()
            for y in (1976, 1977, 1978)
        },
    )
    unedited = CleaningContext.from_config(
        CONFIG_DIR,
        source="ipums_cps_asec",
        crosswalks_dir=CROSSWALKS,
        crosswalk_names={
            s.crosswalk_key for s in pipeline.steps if hasattr(s, "crosswalk_key")
        },
        donors={"cps_1976_78": donors},
    )
    assert result.pre1976_context_hash == unedited.compute_hash()


def test_config_of_another_collection_is_refused(
    bronze_dir: Path, tmp_path: Path
) -> None:
    config = _config_with_samples(tmp_path, [2005])
    path = config / "extract.yaml"
    path.write_text(path.read_text().replace("collection: cps", "collection: usa"))

    for years in (None, [2005]):
        with pytest.raises(ValueError, match="extract.yaml: collection 'usa'"):
            run_cps_silver_pipeline(
                bronze_dir,
                config,
                tmp_path / "silver",
                crosswalks_dir=CROSSWALKS,
                years=years,
            )
    assert not (tmp_path / "silver").exists()


@pytest.mark.usefixtures("fresh_loggers")
def test_changed_year_is_warned_before_its_file_is_replaced(
    bronze_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "silver"
    run_cps_silver_pipeline(bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS)
    old = (out / "2000.parquet").read_bytes()
    _bronze(2000, [30], [1]).write_parquet(bronze_dir / "2000.parquet")

    def killed(df, path):
        raise OSError("killed")

    monkeypatch.setattr(cps_silver_pipeline, "write_polars_parquet", killed)
    with structlog.testing.capture_logs() as logs:
        with pytest.raises(OSError, match="killed"):
            run_cps_silver_pipeline(
                bronze_dir, CONFIG_DIR, out, crosswalks_dir=CROSSWALKS, years=[2000]
            )

    [warning] = [e for e in logs if e["event"] == "cps_silver_year_changed"]
    assert (warning["log_level"], warning["year"]) == ("warning", 2000)
    assert warning["rows"] == {"old": 2, "new": 1}
    assert (out / "2000.parquet").read_bytes() == old


@pytest.mark.usefixtures("fresh_loggers")
def test_run_that_writes_nothing_does_not_warn_of_mixed_versions(
    donor_bronze_dir: Path, tmp_path: Path
) -> None:
    config = tmp_path / "cps"
    shutil.copytree(CONFIG_DIR, config)
    out = tmp_path / "silver"
    _build_donors(donor_bronze_dir, out)
    _edit_deflator(config)

    with structlog.testing.capture_logs() as logs:
        with pytest.raises(ValueError, match="stale"):
            run_cps_silver_pipeline(
                donor_bronze_dir,
                config,
                out,
                crosswalks_dir=CROSSWALKS,
                years=[1970],
            )

    assert "cps_silver_mixed_versions" not in [e["event"] for e in logs]


INEQUALITY_DIR = CONFIG_ROOT / "inequality"


def _swap_bronze(folder: Path, value: float = 300_000.0) -> Path:
    """Every swap year; 2000 has the value of person (HSEQ 1, PERNUM 1)."""
    folder.mkdir(exist_ok=True)
    for year in range(1994, 2011):
        pl.DataFrame(
            {
                "survey_year": [year],
                "h_seq": [1],
                "pppos": [41],
                "source": ["ern_val"],
                "value": [value],
            }
        ).write_parquet(folder / f"{year}.parquet")
    return folder


def test_a_research_without_a_swap_step_reads_no_swap_bronze(tmp_path: Path) -> None:
    pipeline = Pipeline.from_config(CONFIG_DIR / "pipeline.yaml", STEP_BUILDERS)

    assert cps_silver_pipeline._swap_donors(pipeline, None) == {}
    assert cps_silver_pipeline._swap_donors(pipeline, tmp_path / "absent") == {}


@pytest.mark.parametrize("given", [False, True])
def test_missing_swap_bronze_names_the_command(
    bronze_dir: Path, tmp_path: Path, given: bool
) -> None:
    swap = _swap_bronze(tmp_path / "swap")
    (swap / "2003.parquet").unlink()

    with pytest.raises(FileNotFoundError, match="src.jobs.parse_cps_swap"):
        run_cps_silver_pipeline(
            bronze_dir,
            INEQUALITY_DIR,
            tmp_path / "silver",
            crosswalks_dir=CROSSWALKS,
            swap_dir=swap if given else None,
        )


def test_a_hit_takes_the_swap_value_and_the_context_hashes_the_file(
    tmp_path: Path,
) -> None:
    bronze = tmp_path / "bronze"
    bronze.mkdir()
    # 2000: INCLONGJ above T = 150000, so it is a hit.
    frame = _bronze(2000, [30, 40], [1, 1]).with_columns(
        pl.Series("INCLONGJ", [200_000.0, 0.0])
    )
    frame.write_parquet(bronze / "2000.parquet")
    swap = _swap_bronze(tmp_path / "swap")

    def run(out: str):
        return run_cps_silver_pipeline(
            bronze,
            INEQUALITY_DIR,
            tmp_path / out,
            crosswalks_dir=CROSSWALKS,
            years=[2000],
            swap_dir=swap,
        )

    first = run("first")
    silver = pl.read_parquet(first.paths[2000])
    assert silver["earn_longest_job_nom"].to_list() == [300_000, 0]
    assert silver["_prov_longest_job_topcode_method"].to_list() == ["swap", None]
    assert silver["wage_annual_nom"][0] == 300_000

    _swap_bronze(swap, value=310_000.0)
    assert run("second").context_hash != first.context_hash


def test_a_pre1976_context_holds_swap_and_donors(
    donor_bronze_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Pipeline.apply
    seen: dict[int, list[str]] = {}

    def spy(self, df, context):
        seen[df["YEAR"][0]] = sorted(context.donors)
        return original(self, df, context)

    monkeypatch.setattr(Pipeline, "apply", spy)
    out = tmp_path / "silver"
    swap = _swap_bronze(tmp_path / "swap")
    run_cps_silver_pipeline(
        donor_bronze_dir,
        INEQUALITY_DIR,
        out,
        crosswalks_dir=CROSSWALKS,
        swap_dir=swap,
        years=[1970, 1976, 1977, 1978],
    )
    assert seen[1970] == ["census_swap", "cps_1976_78"]
    assert seen[1976] == ["census_swap"]
    # The donors of the first run are current, not stale, in a later one.
    run_cps_silver_pipeline(
        donor_bronze_dir,
        INEQUALITY_DIR,
        out,
        crosswalks_dir=CROSSWALKS,
        swap_dir=swap,
        years=[1970],
    )


@pytest.mark.parametrize("table", ["cps_occ1990dd", "occ1990dd_group"])
def test_without_a_built_table_the_error_names_the_job(
    bronze_dir: Path, tmp_path: Path, table: str
) -> None:
    crosswalks = tmp_path / "crosswalks"
    shutil.copytree(CROSSWALKS, crosswalks)
    (crosswalks / f"{table}.csv").unlink()

    with pytest.raises(ValueError, match="build_occupation_crosswalk"):
        run_cps_silver_pipeline(
            bronze_dir, CONFIG_DIR, tmp_path / "silver", crosswalks_dir=crosswalks
        )
