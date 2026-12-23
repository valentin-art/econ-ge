import polars as pl
import pytest

from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.crosswalk_map import CrosswalkMap

FLAG = "_prov_bridge_missing"


def _crosswalk(**extra: list) -> pl.DataFrame:
    # 10 -> 1 in both eras; 20 -> 2 only before 1992; 30 -> 3 only from 1992.
    data = {
        "EDUC": [10, 20, 10, 30],
        "start_year": [1962, 1962, 1992, 1992],
        "end_year": [1991, 1991, 2025, 2025],
        "educ4": [1, 2, 1, 3],
    }
    data.update(extra)
    return pl.DataFrame(data)


def _context(cw: pl.DataFrame | None = None) -> CleaningContext:
    return CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        crosswalks={"xw": _crosswalk() if cw is None else cw},
    )


def _step(**kwargs) -> CrosswalkMap:
    params = {
        "crosswalk_key": "xw",
        "code_column": "EDUC",
        "output_column": "educ4",
        "missing_values": [999],
    }
    return CrosswalkMap("bridge", **{**params, **kwargs})


def test_range_ends_are_inclusive() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1962, 1991, 1992, 2025],
            "EDUC": [20, 20, 30, 30],
        }
    )
    out, report = _step().apply(df, _context())

    assert out["educ4"].to_list() == [2, 2, 3, 3]
    assert out[FLAG].to_list() == [False] * 4
    assert report.branches_taken["mapped"] == 4


def test_code_mapped_in_one_era_is_unmapped_in_the_other() -> None:
    df = pl.DataFrame({"YEAR": [1991, 1992, 1991, 1992], "EDUC": [20, 20, 30, 30]})
    out, report = _step().apply(df, _context())

    assert out["educ4"].to_list() == [2, None, None, 3]
    assert out[FLAG].to_list() == [False, True, True, False]
    assert report.branches_taken["unmapped"] == 2


def test_year_outside_every_range_is_unmapped() -> None:
    df = pl.DataFrame({"YEAR": [1961, 2026], "EDUC": [10, 10]})
    out, report = _step().apply(df, _context())

    assert out["educ4"].to_list() == [None, None]
    assert report.branches_taken["unmapped"] == 2


def test_branches_warning_and_unchanged_rows() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1970, 1970, 1980, 2000, 2000, 1970],
            "EDUC": [10, 999, None, 77, 77, 55],
            "OTHER": [1, 2, 3, 4, 5, 6],
        }
    )
    out, report = _step().apply(df, _context())

    assert out["educ4"].to_list() == [1, None, None, None, None, None]
    assert out[FLAG].to_list() == [False, True, True, True, True, True]
    assert out.select("YEAR", "EDUC", "OTHER").equals(df)
    assert report.n_in == report.n_out == 6
    assert report.branches_taken == {
        "mapped": 1,
        "missing_code": 1,
        "null_code": 1,
        "unmapped": 3,
    }
    assert sum(report.branches_taken.values()) == report.n_in
    assert len(report.warnings) == 1
    assert "[(1970, 55), (2000, 77)]" in report.warnings[0]


def test_no_warning_without_unmapped_codes() -> None:
    df = pl.DataFrame({"YEAR": [1970, 1970], "EDUC": [10, 999]})
    _, report = _step().apply(df, _context())

    assert report.warnings == []


def test_missing_values_default_empty_treats_code_as_unmapped() -> None:
    df = pl.DataFrame({"YEAR": [1970], "EDUC": [999]})
    _, report = _step(missing_values=[]).apply(df, _context())

    assert report.branches_taken["missing_code"] == 0
    assert report.branches_taken["unmapped"] == 1


def test_output_dtype_cast_and_default() -> None:
    df = pl.DataFrame({"YEAR": [1970], "EDUC": [10]})

    default, _ = _step().apply(df, _context())
    cast, _ = _step(output_dtype="Int8").apply(df, _context())

    assert default["educ4"].dtype == pl.Int64
    assert cast["educ4"].dtype == pl.Int8


def test_row_order_kept_with_code_dtype_mismatch() -> None:
    df = pl.DataFrame(
        {"YEAR": [2000, 1970, 2000], "EDUC": [30, 10, 10]},
        schema={"YEAR": pl.Int64, "EDUC": pl.Int16},
    )
    out, _ = _step().apply(df, _context())

    assert out["educ4"].to_list() == [3, 1, 1]


def test_null_year_raises() -> None:
    df = pl.DataFrame({"YEAR": [1970, None], "EDUC": [10, 10]})

    with pytest.raises(ValueError, match="null YEAR"):
        _step().apply(df, _context())


def test_step_contract() -> None:
    step = _step()

    assert step.required_columns == {"YEAR", "EDUC"}
    assert step.produced_columns == {"educ4", FLAG}
    assert step.is_idempotent


def test_valid_context_has_no_issues() -> None:
    assert _step().validate_context(_context()) == []


def test_validate_missing_crosswalk() -> None:
    ctx = CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))

    issues = _step().validate_context(ctx)

    assert len(issues) == 1
    assert "'xw'" in issues[0]


def test_validate_missing_columns() -> None:
    cw = _crosswalk().drop("end_year", "educ4")

    issues = _step().validate_context(_context(cw))

    assert len(issues) == 2
    assert any("'end_year'" in i for i in issues)
    assert any("'educ4'" in i for i in issues)


def test_validate_start_after_end() -> None:
    cw = _crosswalk(start_year=[1962, 1962, 2030, 1992])

    issues = _step().validate_context(_context(cw))

    assert len(issues) == 1
    assert "start_year > end_year" in issues[0]


def test_validate_overlapping_ranges() -> None:
    # Code 10 is mapped for 1962-1991 and again for 1991-2025.
    cw = _crosswalk(start_year=[1962, 1962, 1991, 1992])

    issues = _step().validate_context(_context(cw))

    assert len(issues) == 1
    assert "overlapping" in issues[0]
    assert "[10]" in issues[0]


def test_validate_adjacent_ranges_do_not_overlap() -> None:
    cw = pl.DataFrame(
        {
            "start_year": [1962, 1992],
            "end_year": [1991, 2025],
            "EDUC": [10, 10],
            "educ4": [1, 1],
        }
    )

    assert _step().validate_context(_context(cw)) == []


def test_validate_output_dtype_not_a_polars_dtype() -> None:
    issues = _step(output_dtype="Int88").validate_context(_context())

    assert len(issues) == 1
    assert "'Int88'" in issues[0]


def test_validate_missing_value_that_is_a_crosswalk_code() -> None:
    issues = _step(missing_values=[999, 20]).validate_context(_context())

    assert len(issues) == 1
    assert "[20]" in issues[0]
