"""D-51: the production cps_race_race3 crosswalk, checked against the IPUMS RACE codes."""

from pathlib import Path

import polars as pl
from occupation_stub import CROSSWALKS

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext
from src.cleaning.steps.registry import STEP_BUILDERS

ROOT = Path(__file__).parents[3] / "config" / "cleaning"
CPS = ROOT / "cps"
FLAG = "_prov_race_bridge_missing"

# IPUMS CPS RACE dictionary (data/reference/ipums/cps/cps_00032.json), every code
# except 999 (Blank), which is missing (D-55, provisional, Q-9).
IPUMS_RACE_CODES = [
    100, 200, 300, 650, 651, 652, 700,
    *range(801, 820),
    820, 830,
]  # fmt: skip


def _context() -> CleaningContext:
    return CleaningContext.from_config(
        config_dir=CPS, source="ipums_cps_asec", crosswalks_dir=CROSSWALKS
    )


def _bridge(years: list[int], codes: list[int | None]):
    df = pl.DataFrame(
        {"YEAR": years, "RACE": codes}, schema_overrides={"RACE": pl.Int64}
    )
    pipeline = Pipeline.from_config(CPS / "pipeline.yaml", STEP_BUILDERS)
    step = next(s for s in pipeline.steps if s.name == "race_bridge")
    return step.apply(df, _context())


def test_white_black_and_other_codes() -> None:
    out, report = _bridge([2000] * 5, [100, 200, 300, 651, 801])

    assert out["race3"].to_list() == [1, 2, 3, 3, 3]
    assert out["race3"].dtype == pl.Int8
    assert out[FLAG].to_list() == [False] * 5
    assert report.branches_taken["mapped"] == 5


def test_every_ipums_code_maps_to_1_2_or_3_in_every_era() -> None:
    expected = [1, 2] + [3] * (len(IPUMS_RACE_CODES) - 2)
    for year in (1962, 1991, 2003, 2025):
        out, report = _bridge([year] * len(IPUMS_RACE_CODES), IPUMS_RACE_CODES)

        assert out["race3"].to_list() == expected
        assert report.warnings == []


def test_csv_lists_exactly_the_ipums_codes_in_one_band() -> None:
    cw = _context().crosswalks["cps_race_race3"]

    assert set(cw["start_year"]) == {1962}
    assert set(cw["end_year"]) == {2025}
    assert sorted(cw["RACE"].to_list()) == sorted(IPUMS_RACE_CODES)
    assert cw["label"].null_count() == 0


def test_999_is_missing_not_other() -> None:
    out, report = _bridge([1990, 2010], [999, 999])

    assert out["race3"].to_list() == [None, None]
    assert out[FLAG].to_list() == [True, True]
    assert report.branches_taken["missing_code"] == 2
    assert report.warnings == []


def test_null_gives_null_with_flag() -> None:
    out, report = _bridge([2000, 2000], [None, 100])

    assert out["race3"].to_list() == [None, 1]
    assert out[FLAG].to_list() == [True, False]
    assert report.branches_taken["null_code"] == 1


def test_unknown_code_warns_and_gives_null() -> None:
    out, report = _bridge([2000, 2000], [555, 200])

    assert out["race3"].to_list() == [None, 2]
    assert out[FLAG].to_list() == [True, False]
    assert report.branches_taken["unmapped"] == 1
    assert report.warnings


def test_production_pipeline_is_consistent_with_the_crosswalk() -> None:
    pipeline = Pipeline.from_config(CPS / "pipeline.yaml", STEP_BUILDERS)

    assert pipeline.validate_compatibility() == []
    assert pipeline.validate_against_context(_context()) == []
