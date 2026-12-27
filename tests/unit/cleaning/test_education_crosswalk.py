"""D-45, D-79: the education crosswalks, checked against hand-written tables."""

from pathlib import Path

import polars as pl
import pytest
from occupation_stub import CROSSWALKS

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext
from src.cleaning.steps.crosswalk_map import CrosswalkMap
from src.cleaning.steps.registry import STEP_BUILDERS

ROOT = Path(__file__).parents[3] / "config" / "cleaning"
CPS = ROOT / "cps"
FLAG = "_prov_education_bridge_missing"

# aa_clean/clean7909km.do:69-77 (grade completed, surveys 1962-1991).
BEFORE_1992 = {
    **dict.fromkeys([0, 2, 10, 11, 12, 13, 14, 20, 21, 22, 30, 31, 32, 40, 50, 60], 1),
    **dict.fromkeys([70, 72], 2),
    **dict.fromkeys([73, 80, 90, 100], 3),  # 73: D-89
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


def _bridge(
    years: list[int], codes: list[int | None], crosswalk: str = "cps_educ_educ4"
):
    """The step is built here, so the default of pipeline.yaml is not read."""
    df = pl.DataFrame(
        {"YEAR": years, "EDUC": codes}, schema_overrides={"EDUC": pl.Int64}
    )
    step = CrosswalkMap(
        "education_bridge",
        crosswalk,
        "EDUC",
        "educ_group",
        missing_values=[1, 999],
        output_dtype="Int8",
    )
    return step.apply(df, _context())


@pytest.mark.parametrize(
    "year, table",
    [(1962, BEFORE_1992), (1991, BEFORE_1992), (1992, FROM_1992), (2025, FROM_1992)],
)
def test_every_code_maps_as_written_at_the_era_ends(year: int, table: dict) -> None:
    out, report = _bridge([year] * len(table), list(table))

    assert out["educ_group"].to_list() == list(table.values())
    assert out["educ_group"].dtype == pl.Int8
    assert out[FLAG].to_list() == [False] * len(table)
    assert report.branches_taken["mapped"] == len(table)


def test_csv_has_exactly_the_written_rows() -> None:
    cw = _context().crosswalks["cps_educ_educ4"]
    rows = {
        (s, e, c, v)
        for s, e, c, v in cw.select(
            "start_year", "end_year", "EDUC", "educ_group"
        ).rows()
    }
    expected = {(1962, 1991, c, v) for c, v in BEFORE_1992.items()} | {
        (1992, 2025, c, v) for c, v in FROM_1992.items()
    }
    assert rows == expected
    assert cw["label"].null_count() == 0


@pytest.mark.parametrize("crosswalk", ["cps_educ_educ4", "cps_educ_educ5"])
def test_72_ends_in_1991_and_73_changes_group_in_1992(crosswalk: str) -> None:
    # D-89; aa_clean/clean7678km.do:89.
    out, report = _bridge(
        [1991, 1992, 1962, 1991, 1992], [72, 72, 73, 73, 73], crosswalk
    )

    assert out["educ_group"].to_list() == [2, None, 3, 3, 2]
    assert out[FLAG].to_list() == [False, True, False, False, False]
    assert report.branches_taken["unmapped"] == 1


def test_71_is_high_school_and_0_is_below_high_school() -> None:
    out, _ = _bridge([1992, 1992, 2010], [71, 0, 0])

    assert out["educ_group"].to_list() == [2, 1, 1]


def test_1_999_and_null_give_null_with_flag() -> None:
    out, report = _bridge([1980, 2010, 2010, 1980], [1, 999, None, 11])

    assert out["educ_group"].to_list() == [None, None, None, 1]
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


@pytest.mark.parametrize("sex, race3", [(s, r) for s in (1, 2) for r in (1, 2, 3)])
def test_1991_code_73_is_12_years_in_every_cell(sex: int, race3: int) -> None:
    # D-89 keeps 12 years; 1992 keeps the do-file constants (grdatn 39).
    assert _years(1991, 73, sex, race3)[0]["educ_years"].to_list() == [12.0]


def test_1992_code_73_keeps_the_do_file_constant() -> None:
    # aa_clean/cps_exper_post92.do, grdatn 39, white male.
    assert _years(1992, 73, 1, 1)[0]["educ_years"].to_list() == [11.99]


def test_pre_1992_group_codes_are_midpoints() -> None:
    values = [_years(1970, c, 1, 1)[0]["educ_years"][0] for c in (10, 20, 30)]

    assert values == [2.5, 5.5, 7.5]


def test_null_race3_gives_null_and_flag() -> None:
    out, report = _years(2000, 111, 1, None)

    assert out["educ_years"].to_list() == [None]
    assert out[YEARS_FLAG].to_list() == [True]
    assert report.branches_taken["key_missing"] == 1


@pytest.mark.parametrize("code", [1, 999])
def test_educ_1_and_999_are_missing(code: int) -> None:
    out, report = _years(2000, code, 1, 1)

    assert out["educ_years"].to_list() == [None]
    assert report.branches_taken["missing_code"] == 1


# aa_clean/cps_exper_post92.do:8-101, by grdatn: (WM, BM, OM, WF, BF, OF), where
# W/B/O = _race 1/2/3 and M/F = female 0/1.
POST92_GRDATN = {
    31: (0.32, 0.92, 0.62, 0.62, 0.00, 0.31),  # also grdatn 00
    32: (3.19, 3.28, 3.24, 3.15, 2.90, 3.03),
    33: (7.24, 7.04, 7.14, 7.23, 7.03, 7.13),  # also grdatn 34
    35: (8.97, 9.02, 9.00, 8.99, 9.05, 9.02),
    36: (9.92, 9.91, 9.92, 9.95, 9.99, 9.97),
    37: (10.86, 10.90, 10.88, 10.87, 10.85, 10.86),
    38: (11.58, 11.41, 11.50, 11.73, 11.64, 11.69),
    39: (11.99, 11.98, 11.99, 12.00, 12.00, 12.00),
    40: (13.48, 13.57, 13.53, 13.35, 13.43, 13.47),
    41: (14.23, 14.33, 14.28, 14.22, 14.33, 14.28),  # also grdatn 42
    43: (16.17, 16.13, 16.15, 16.15, 16.04, 16.10),
    44: (17.68, 17.51, 17.60, 17.64, 17.69, 17.67),
    45: (17.71, 17.83, 17.77, 17.00, 17.40, 17.20),
    46: (17.83, 18.00, 17.92, 17.76, 18.00, 17.88),
}
# EDUC codes (D-45) of each grdatn row above.
GRDATN_EDUC = {
    31: (0, 2),
    32: (10,),
    33: (20, 30),
    35: (40,),
    36: (50,),
    37: (60,),
    38: (71,),
    39: (73,),
    40: (81,),
    41: (91, 92),
    43: (111,),
    44: (123,),
    45: (124,),
    46: (125,),
}
# Cell order of the tuples: (sex, race3) with sex 1/2 = female 0/1, race3 = _race.
POST92_CELLS = ((1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (2, 3))


def test_post_1992_educ_years_match_the_do_file() -> None:
    expected = {
        (educ, sex, race3): value
        for grdatn, values in POST92_GRDATN.items()
        for educ in GRDATN_EDUC[grdatn]
        for (sex, race3), value in zip(POST92_CELLS, values)
    }
    cw = _context().crosswalks["cps_educ_years"].filter(pl.col("start_year") == 1992)
    got = {
        (e, s, r): v
        for e, s, r, v in cw.select("EDUC", "sex", "race3", "educ_years").rows()
    }

    assert set(cw["end_year"].to_list()) == {2025}
    assert got == pytest.approx(expected)


def test_every_educ4_code_has_all_six_cells_in_both_eras() -> None:
    crosswalks = _context().crosswalks
    cells = {(s, r) for s in (1, 2) for r in (1, 2, 3)}
    for era, end, table in ((1962, 1991, BEFORE_1992), (1992, 2025, FROM_1992)):
        cw = crosswalks["cps_educ_years"].filter(pl.col("start_year") == era)
        assert set(cw["end_year"].to_list()) == {end}
        for code in table:
            got = set(cw.filter(pl.col("EDUC") == code).select("sex", "race3").rows())
            assert got == cells, (era, code)
        assert set(cw["EDUC"].to_list()) == set(table)


def test_educ_years_crosswalk_validates() -> None:
    pipeline = Pipeline.from_config(CPS / "pipeline.yaml", STEP_BUILDERS)
    step = next(s for s in pipeline.steps if s.name == "schooling_years")

    assert step.validate_context(_context()) == []


# D-79, aa_clean/clean7909km.do:76-77, 458-459: college (4) and post-college (5);
# groups 1-3 are those of educ4. Code 120 (5+ years) has no row.
EDUC5_BEFORE_1992 = {
    **dict.fromkeys([0, 2, 10, 11, 12, 13, 14, 20, 21, 22, 30, 31, 32, 40, 50, 60], 1),
    **dict.fromkeys([70, 72], 2),
    **dict.fromkeys([73, 80, 90, 100], 3),
    **dict.fromkeys([110, 121], 4),
    122: 5,
}
EDUC5_FROM_1992 = {
    **dict.fromkeys([0, 2, 10, 20, 30, 40, 50, 60], 1),
    **dict.fromkeys([71, 73], 2),
    **dict.fromkeys([81, 91, 92], 3),
    111: 4,
    **dict.fromkeys([123, 124, 125], 5),
}


@pytest.mark.parametrize(
    "year, table",
    [
        (1962, EDUC5_BEFORE_1992),
        (1991, EDUC5_BEFORE_1992),
        (1992, EDUC5_FROM_1992),
        (2025, EDUC5_FROM_1992),
    ],
)
def test_educ5_codes_map_as_written_at_the_era_ends(year: int, table: dict) -> None:
    out, _ = _bridge([year] * len(table), list(table), "cps_educ_educ5")

    assert out["educ_group"].to_list() == list(table.values())
    assert out[FLAG].to_list() == [False] * len(table)


def test_educ5_csv_has_exactly_the_written_rows_with_the_educ4_labels() -> None:
    crosswalks = _context().crosswalks
    cw = crosswalks["cps_educ_educ5"]
    keys = ["start_year", "end_year", "EDUC"]
    expected = {(1962, 1991, c, v) for c, v in EDUC5_BEFORE_1992.items()} | {
        (1992, 2025, c, v) for c, v in EDUC5_FROM_1992.items()
    }

    assert cw.columns == [*keys, "educ_group", "label"]
    assert cw.height == len(expected)
    assert set(cw.select(*keys, "educ_group").rows()) == expected
    labels4 = crosswalks["cps_educ_educ4"].select(*keys, "label")
    assert set(cw.select(*keys, "label").rows()) <= set(labels4.rows())


def test_educ5_leaves_code_120_unmapped_with_a_warning() -> None:
    out, report = _bridge([1980], [120], "cps_educ_educ5")

    assert out["educ_group"].to_list() == [None]
    assert out[FLAG].to_list() == [True]
    assert "[(1980, 120)]" in report.warnings[0]
