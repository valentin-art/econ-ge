"""D-45: the production cps_educ_educ4 crosswalk, checked against a hand-written table."""

from pathlib import Path

import polars as pl
import pytest

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext
from src.cleaning.steps.registry import STEP_BUILDERS

ROOT = Path(__file__).parents[3] / "config" / "cleaning"
CPS = ROOT / "cps"
CROSSWALKS = ROOT / "crosswalks"
FLAG = "_prov_education_bridge_missing"

# aa_clean/clean7909km.do:69-77 (grade completed, surveys 1962-1991).
BEFORE_1992 = {
    **dict.fromkeys([0, 2, 10, 11, 12, 13, 14, 20, 21, 22, 30, 31, 32, 40, 50, 60], 1),
    **dict.fromkeys([70, 72], 2),
    **dict.fromkeys([80, 90, 100], 3),
    **dict.fromkeys([110, 120, 121, 122], 4),
}
# aa_clean/clean7909km.do:455-459 (attainment, surveys 1992-2025).
FROM_1992 = {
    **dict.fromkeys([0, 2, 10, 20, 30, 40, 50, 60], 1),
    **dict.fromkeys([71, 73], 2),
    **dict.fromkeys([81, 91, 92], 3),
    **dict.fromkeys([111, 123, 124, 125], 4),
}


def _context() -> CleaningContext:
    return CleaningContext.from_config(
        config_dir=CPS, source="ipums_cps_asec", crosswalks_dir=CROSSWALKS
    )


def _bridge(years: list[int], codes: list[int | None]):
    df = pl.DataFrame(
        {"YEAR": years, "EDUC": codes}, schema_overrides={"EDUC": pl.Int64}
    )
    pipeline = Pipeline.from_config(CPS / "pipeline.yaml", STEP_BUILDERS)
    step = next(s for s in pipeline.steps if s.name == "education_bridge")
    return step.apply(df, _context())


@pytest.mark.parametrize(
    "year, table",
    [(1962, BEFORE_1992), (1991, BEFORE_1992), (1992, FROM_1992), (2025, FROM_1992)],
)
def test_every_code_maps_as_written_at_the_era_ends(year: int, table: dict) -> None:
    out, report = _bridge([year] * len(table), list(table))

    assert out["educ4"].to_list() == list(table.values())
    assert out["educ4"].dtype == pl.Int8
    assert out[FLAG].to_list() == [False] * len(table)
    assert report.branches_taken["mapped"] == len(table)


def test_csv_has_exactly_the_written_rows() -> None:
    cw = _context().crosswalks["cps_educ_educ4"]
    rows = {
        (s, e, c, v)
        for s, e, c, v in cw.select("start_year", "end_year", "EDUC", "educ4").rows()
    }
    expected = {(1962, 1991, c, v) for c, v in BEFORE_1992.items()} | {
        (1992, 2025, c, v) for c, v in FROM_1992.items()
    }
    assert rows == expected
    assert cw["label"].null_count() == 0


def test_72_and_73_swap_at_1992() -> None:
    out, report = _bridge([1991, 1992, 1991, 1992], [72, 72, 73, 73])

    assert out["educ4"].to_list() == [2, None, None, 2]
    assert out[FLAG].to_list() == [False, True, True, False]
    assert report.branches_taken["unmapped"] == 2


def test_71_is_high_school_and_0_is_below_high_school() -> None:
    out, _ = _bridge([1992, 1992, 2010], [71, 0, 0])

    assert out["educ4"].to_list() == [2, 1, 1]


def test_1_999_and_null_give_null_with_flag() -> None:
    out, report = _bridge([1980, 2010, 2010, 1980], [1, 999, None, 11])

    assert out["educ4"].to_list() == [None, None, None, 1]
    assert out[FLAG].to_list() == [True, True, True, False]
    assert report.branches_taken["missing_code"] == 2
    assert report.branches_taken["null_code"] == 1
    assert report.warnings == []


def test_context_hash_changes_with_the_csv(tmp_path: Path) -> None:
    text = (CROSSWALKS / "cps_educ_educ4.csv").read_text()
    changed = tmp_path / "crosswalks"
    changed.mkdir()
    (changed / "cps_educ_educ4.csv").write_text(
        text.replace("1992,2025,71,2", "1992,2025,71,1")
    )
    other = CleaningContext.from_config(
        config_dir=CPS, source="ipums_cps_asec", crosswalks_dir=changed
    )

    assert other.compute_hash() != _context().compute_hash()


def test_production_pipeline_is_consistent_with_the_crosswalk() -> None:
    pipeline = Pipeline.from_config(CPS / "pipeline.yaml", STEP_BUILDERS)

    assert pipeline.validate_compatibility() == []
    assert pipeline.validate_against_context(_context()) == []


# D-51 educ_years: the schooling_years step, keyed EDUC x sex x race3.
YEARS_FLAG = "_prov_schooling_years_missing"


def _years(year: int, educ: int, sex: int | None, race3: int | None):
    df = pl.DataFrame(
        {"YEAR": [year], "EDUC": [educ], "sex": [sex], "race3": [race3]},
        schema_overrides={
            "EDUC": pl.Int64,
            "sex": pl.Int8,
            "race3": pl.Int8,
        },
    )
    pipeline = Pipeline.from_config(CPS / "pipeline.yaml", STEP_BUILDERS)
    step = next(s for s in pipeline.steps if s.name == "schooling_years")
    return step.apply(df, _context())


@pytest.mark.parametrize(
    "sex, race3, value",
    [(1, 1, 16.17), (2, 2, 16.04), (2, 1, 16.15), (1, 3, 16.15)],
)
def test_2000_bachelors_cells_follow_the_do_file(
    sex: int, race3: int, value: float
) -> None:
    # aa_clean/cps_exper_post92.do:18, 34, 50, 66, 82, 98 (grdatn 43).
    out, report = _years(2000, 111, sex, race3)

    assert out["educ_years"].to_list() == [value]
    assert out["educ_years"].dtype == pl.Float64
    assert out[YEARS_FLAG].to_list() == [False]


def test_2000_doctorate_black_female_is_18() -> None:
    # aa_clean/cps_exper_post92.do:69 (grdatn 46, _race 2, female 1).
    out, _ = _years(2000, 125, 2, 2)

    assert out["educ_years"].to_list() == [18.0]


def test_2000_professional_white_female_is_17() -> None:
    # aa_clean/cps_exper_post92.do:36 (grdatn 45, _race 1, female 1).
    out, _ = _years(2000, 124, 2, 1)

    assert out["educ_years"].to_list() == [17.0]


@pytest.mark.parametrize("sex, race3", [(s, r) for s in (1, 2) for r in (1, 2, 3)])
def test_1985_four_years_of_college_is_16_in_every_cell(sex: int, race3: int) -> None:
    out, _ = _years(1985, 110, sex, race3)

    assert out["educ_years"].to_list() == [16.0]


def test_pre_1992_group_codes_are_midpoints() -> None:
    values = [_years(1970, c, 1, 1)[0]["educ_years"][0] for c in (10, 20, 30)]

    assert values == [2.5, 5.5, 7.5]


def test_null_race3_gives_null_and_flag() -> None:
    out, report = _years(2000, 111, 1, None)

    assert out["educ_years"].to_list() == [None]
    assert out[YEARS_FLAG].to_list() == [True]
    assert report.branches_taken["key_missing"] == 1


def test_educ_1_and_999_are_missing() -> None:
    out, report = _years(2000, 999, 1, 1)

    assert out["educ_years"].to_list() == [None]
    assert report.branches_taken["missing_code"] == 1


def test_every_educ4_code_has_all_six_cells_in_both_eras() -> None:
    crosswalks = _context().crosswalks
    cells = {(s, r) for s in (1, 2) for r in (1, 2, 3)}
    for era, table in ((1962, BEFORE_1992), (1992, FROM_1992)):
        cw = crosswalks["cps_educ_years"].filter(pl.col("start_year") == era)
        for code in table:
            got = set(cw.filter(pl.col("EDUC") == code).select("sex", "race3").rows())
            assert got == cells, (era, code)
        assert set(cw["EDUC"].to_list()) == set(table)


def test_educ_years_crosswalk_validates() -> None:
    pipeline = Pipeline.from_config(CPS / "pipeline.yaml", STEP_BUILDERS)
    step = next(s for s in pipeline.steps if s.name == "schooling_years")

    assert step.validate_context(_context()) == []
