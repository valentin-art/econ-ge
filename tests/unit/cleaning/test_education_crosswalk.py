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
