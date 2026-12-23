import polars as pl
import pytest

from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.band_flag import BandFlag


def _context() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


def test_min_value_is_inclusive_and_null_stays_null() -> None:
    df = pl.DataFrame({"h": [34.0, 35.0, 98.0, None]})

    result, report = BandFlag("ft", "h", "full_time", min_value=35).apply(
        df, _context()
    )

    assert result["full_time"].to_list() == [False, True, True, None]
    assert result["full_time"].dtype == pl.Boolean
    assert result["h"].to_list() == [34.0, 35.0, 98.0, None]
    assert report.n_in == report.n_out == 4
    assert report.branches_taken == {"true": 2, "false": 1, "missing": 1}


def test_null_where_nulls_flag_and_counts_nulled() -> None:
    df = pl.DataFrame(
        {
            "h": [40.0, 30.0, 40.0, None, 40.0],
            "imp": [True, True, False, True, None],
        }
    )

    step = BandFlag("ft", "h", "ft", min_value=35, null_where="imp")
    result, report = step.apply(df, _context())

    assert result["ft"].to_list() == [None, None, True, None, True]
    assert report.branches_taken == {"true": 2, "false": 0, "nulled": 2, "missing": 1}
    assert step.required_columns == {"h", "imp"}


def test_null_where_is_in_the_fingerprint() -> None:
    plain = BandFlag("ft", "h", "ft", min_value=35)
    nulling = BandFlag("ft", "h", "ft", min_value=35, null_where="imp")
    assert plain.fingerprint() != nulling.fingerprint()
    assert nulling.fingerprint()["null_where"] == "imp"


def test_max_value_is_inclusive() -> None:
    df = pl.DataFrame({"h": [10.0, 20.0, 21.0]})

    result, report = BandFlag("f", "h", "o", max_value=20).apply(df, _context())

    assert result["o"].to_list() == [True, True, False]
    assert report.branches_taken == {"true": 2, "false": 1, "missing": 0}


def test_both_bounds() -> None:
    df = pl.DataFrame({"h": [9.0, 10.0, 20.0, 21.0]})

    result, _ = BandFlag("f", "h", "o", min_value=10, max_value=20).apply(
        df, _context()
    )

    assert result["o"].to_list() == [False, True, True, False]


def test_no_bound_or_inverted_bounds_raise() -> None:
    with pytest.raises(ValueError, match="at least one"):
        BandFlag("f", "h", "o")
    with pytest.raises(ValueError, match="never be True"):
        BandFlag("f", "h", "o", min_value=5, max_value=1)


def test_columns_contract() -> None:
    step = BandFlag("f", "h", "o", min_value=1)

    assert step.required_columns == frozenset({"h"})
    assert step.produced_columns == frozenset({"o"})
