import polars as pl
import pytest

from pathlib import Path

from src.cleaning.context import (
    AllocationBand,
    AllocationConfig,
    CleaningContext,
    SourceProfile,
)
from src.cleaning.steps.allocation_flag import AllocationFlag


def _context(uncovered_years: str = "warning") -> CleaningContext:
    return CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        allocation={
            "wage": AllocationConfig(
                not_allocated_codes=(0,),
                bands=(
                    AllocationBand(
                        start_year=1970, end_year=1980, allocated_codes=(1,)
                    ),
                    AllocationBand(
                        start_year=1981, end_year=1990, allocated_codes=(1, 2, 3)
                    ),
                ),
                uncovered_years=uncovered_years,
            )
        },
    )


def _step() -> AllocationFlag:
    return AllocationFlag("wage_allocation")


def test_codes_map_per_band_and_unchanged_columns() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1975, 1975, 1985, 1985, 1985],
            "QINCWAGE": [0, 2, 0, 2, 3],
            "INCWAGE": [1, 2, 3, 4, 5],
        }
    )
    out, report = _step().apply(df, _context())

    # 1975 band allocates {1} only, so code 2 is unknown -> null; 1985 allocates 2, 3.
    assert out["_prov_wage_allocation_allocated"].to_list() == [
        False,
        None,
        False,
        True,
        True,
    ]
    assert out["_prov_wage_allocation_allocated"].dtype == pl.Boolean
    assert out.select("YEAR", "QINCWAGE", "INCWAGE").equals(df)
    assert (report.n_in, report.n_out) == (5, 5)
    assert report.branches_taken == {
        "allocated": 2,
        "not_allocated": 2,
        "flag_null": 0,
        "unknown_code": 1,
        "no_band_for_year": 0,
        "flag_column_absent": 0,
    }


def test_null_code_is_null_flag_without_warning() -> None:
    df = pl.DataFrame({"YEAR": [1985, 1985], "QINCWAGE": [None, 1]})
    out, report = _step().apply(df, _context())

    assert out["_prov_wage_allocation_allocated"].to_list() == [None, True]
    assert report.branches_taken["flag_null"] == 1
    assert report.branches_taken["unknown_code"] == 0
    assert report.warnings == []


def test_unknown_code_is_null_and_warns_with_the_codes() -> None:
    df = pl.DataFrame({"YEAR": [1985, 1985], "QINCWAGE": [9, 0]})
    out, report = _step().apply(df, _context())

    assert out["_prov_wage_allocation_allocated"].to_list() == [None, False]
    assert report.branches_taken["unknown_code"] == 1
    assert len(report.warnings) == 1 and "[9]" in report.warnings[0]


def test_year_without_band_warns_and_gives_null() -> None:
    # Code 0 is in not_allocated_codes, yet no band covers 1960 -> still null.
    df = pl.DataFrame({"YEAR": [1960, 1985], "QINCWAGE": [0, 1]})
    out, report = _step().apply(df, _context("warning"))

    assert out["_prov_wage_allocation_allocated"].to_list() == [None, True]
    assert report.branches_taken["no_band_for_year"] == 1
    assert report.branches_taken["unknown_code"] == 0
    assert "[1960]" in report.warnings[0]


def test_year_without_band_raises_under_error_policy() -> None:
    df = pl.DataFrame({"YEAR": [1960], "QINCWAGE": [1]})
    with pytest.raises(ValueError, match=r"\[1960\]"):
        _step().apply(df, _context("error"))


def test_absent_flag_column_gives_null_flag_and_warning_not_error() -> None:
    df = pl.DataFrame({"YEAR": [1985, 1985, 1975], "INCWAGE": [1, 2, 3]})
    step = _step()
    assert step.required_columns == frozenset({"YEAR"})
    out, report = step.apply(df, _context())

    flag = out["_prov_wage_allocation_allocated"]
    assert flag.dtype == pl.Boolean and flag.null_count() == 3
    assert report.n_out == 3
    assert report.branches_taken == {
        "allocated": 0,
        "not_allocated": 0,
        "flag_null": 0,
        "unknown_code": 0,
        "no_band_for_year": 0,
        "flag_column_absent": 3,
    }
    assert "QINCWAGE" in report.warnings[0] and "[1975, 1985]" in report.warnings[0]


def test_null_year_raises() -> None:
    df = pl.DataFrame({"YEAR": [1985, None], "QINCWAGE": [1, 1]})
    with pytest.raises(ValueError, match="null YEAR"):
        _step().apply(df, _context())


def test_validate_context_flags_missing_allocation_key() -> None:
    assert _step().validate_context(_context()) == []
    issues = AllocationFlag("x", allocation_key="nope").validate_context(_context())
    assert len(issues) == 1 and "nope" in issues[0]


def test_produced_columns_name() -> None:
    assert _step().produced_columns == frozenset({"_prov_wage_allocation_allocated"})


def test_production_config_flags_codes_and_rejects_year_beyond_band() -> None:
    production = Path(__file__).parents[4] / "config" / "cleaning" / "cps"
    context = CleaningContext.from_config(
        config_dir=production, source="ipums_cps_asec"
    )
    df = pl.DataFrame(
        {"YEAR": [1975] * 6, "QINCWAGE": [0, 1, 2, 3, None, 7]},
        schema_overrides={"QINCWAGE": pl.Int64},
    )
    out, report = _step().apply(df, context)

    assert out["_prov_wage_allocation_allocated"].to_list() == [
        False, True, True, True, None, None
    ]  # fmt: skip
    assert report.branches_taken["not_allocated"] == 1
    assert report.branches_taken["allocated"] == 3
    assert report.branches_taken["flag_null"] == 1
    assert report.branches_taken["unknown_code"] == 1

    with pytest.raises(ValueError, match="2026"):
        _step().apply(pl.DataFrame({"YEAR": [2026], "QINCWAGE": [1]}), context)
