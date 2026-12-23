import polars as pl
import pytest

from src.cleaning.context import CleaningContext, DonorFrame, SourceProfile
from src.cleaning.pre1976 import bridge_weeks_aa_cell_means

KEY = "cps_1976_78"


def _donors() -> pl.DataFrame:
    # (sex, race3, WKSWORK2, weeks_worked); the last five rows are not donors:
    # weeks 0, weeks null, code 9, null sex, null race3.
    rows = [
        (1, 1, 2, 14.0),
        (1, 1, 2, 14.0),
        (1, 1, 2, 20.0),  # cell (1,1,2): (14 + 14 + 20) / 3 = 16
        (1, 1, 4, 40.0),
        (1, 1, 4, 44.0),  # cell (1,1,4): 42
        (2, 2, 2, 30.0),  # 30 is outside 14-26: the one bracket mismatch
        (2, 2, 2, 20.0),  # cell (2,2,2): (30 + 20) / 2 = 25
        (1, 1, 2, 0.0),
        (1, 1, 2, None),
        (1, 1, 9, 20.0),
        (None, 1, 2, 50.0),
        (1, None, 2, 50.0),
    ]
    return pl.DataFrame(
        rows,
        schema={
            "sex": pl.Int8,
            "race3": pl.Int8,
            "WKSWORK2": pl.Int64,
            "weeks_worked": pl.Float64,
        },
        orient="row",
    )


def _context(donors: pl.DataFrame | None = None) -> CleaningContext:
    return CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        donors={}
        if donors is None
        else {KEY: DonorFrame(frame=donors, sha256={1976: "x"})},
    )


def _bridge(df: pl.DataFrame, context: CleaningContext):
    return bridge_weeks_aa_cell_means(
        df, context, donor_key=KEY, first_observed_year=1976
    )


def _rows() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "survey_year": [1970] * 7 + [1976, 1970],
            "sex": [1, 1, 2, 1, 1, 1, None, 1, 2],
            "race3": [1, 1, 2, 1, 1, 1, 1, 1, 1],
            "WKSWORK2": [2, 4, 2, 0, 9, None, 2, 2, 6],
            "weeks_worked": [None] * 7 + [33.0, None],
        },
        schema_overrides={"sex": pl.Int8, "race3": pl.Int8},
    )


def test_pre_1976_rows_get_unweighted_donor_cell_means() -> None:
    result = _bridge(_rows(), _context(_donors()))

    # (1,1,2) -> 16, (1,1,4) -> 42, (2,2,2) -> 25; code 0 -> 0; code 9 and null code
    # -> null; null sex and the empty cell (2,1,6) -> null; 1976 row unchanged.
    assert result.df["weeks_worked"].to_list() == [
        16.0, 42.0, 25.0, 0.0, None, None, None, 33.0, None,
    ]  # fmt: skip
    # Only the cell means are flagged, not the 0 or the 1976+ row.
    assert result.df["_prov_weeks_bridge_imputed"].to_list() == [
        True, True, True, False, False, False, False, False, False,
    ]  # fmt: skip


def test_no_cell_is_counted_and_warned_and_mismatch_counted() -> None:
    result = _bridge(_rows(), _context(_donors()))

    assert result.branches == {"donor_bracket_mismatch": 1, "no_cell": 2}
    assert len(result.warnings) == 1
    assert "2 row(s)" in result.warnings[0]


def test_fits_list_each_cell_with_mean_and_count() -> None:
    result = _bridge(_rows(), _context(_donors()))

    assert result.fits == {
        "cells": [
            {"sex": 1, "race3": 1, "WKSWORK2": 2, "mean": 16.0, "n": 3},
            {"sex": 1, "race3": 1, "WKSWORK2": 4, "mean": 42.0, "n": 2},
            {"sex": 2, "race3": 2, "WKSWORK2": 2, "mean": 25.0, "n": 2},
        ]
    }


def test_year_1976_plus_needs_no_donors_and_is_unchanged() -> None:
    df = _rows().filter(pl.col("survey_year") == 1976)

    result = _bridge(df, _context())

    assert result.df["weeks_worked"].to_list() == [33.0]
    assert result.df["_prov_weeks_bridge_imputed"].to_list() == [False]


def test_pre_1976_without_donors_raises() -> None:
    with pytest.raises(ValueError, match=KEY):
        _bridge(_rows(), _context())
