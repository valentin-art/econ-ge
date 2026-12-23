import polars as pl
import pytest

from src.cleaning.context import CleaningContext, DonorFrame, SourceProfile
from src.cleaning.pre1976 import bridge_weeks_aa_cell_means, impute_hours_aa_regression

KEY = "cps_1976_78"


def _donors() -> pl.DataFrame:
    # (sex, race3, WKSWORK2, weeks_worked); the last five rows are not donors:
    # weeks 0, weeks null, code 9, null sex, null race3.
    rows = [
        (1, 1, 2, 14.0),
        (1, 1, 2, 14.0),
        (1, 1, 2, 20.0),  # cell (1,1,2): (14 + 14 + 20) / 3 = 16
        (1, 1, 4, 40.0),
        (1, 1, 4, 44.0),
        (1, 1, 4, 47.0),  # bracket 4 is 40-47: top edge, not a mismatch
        (1, 1, 4, 48.0),  # mismatch (above)
        (1, 1, 4, 39.0),  # mismatch (below); cell (1,1,4): 218 / 5 = 43.6
        (2, 2, 2, 30.0),  # 30 is outside 14-26: a bracket mismatch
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

    # (1,1,2) -> 16, (1,1,4) -> 43.6, (2,2,2) -> 25; code 0 -> 0; code 9 and null code
    # -> null; null sex and the empty cell (2,1,6) -> null; 1976 row unchanged.
    assert result.df["weeks_worked"].to_list() == [
        16.0, 43.6, 25.0, 0.0, None, None, None, 33.0, None,
    ]  # fmt: skip
    # Only the cell means are flagged, not the 0 or the 1976+ row.
    assert result.df["_prov_weeks_bridge_imputed"].to_list() == [
        True, True, True, False, False, False, False, False, False,
    ]  # fmt: skip


def test_no_cell_is_counted_and_warned_and_mismatch_counted() -> None:
    result = _bridge(_rows(), _context(_donors()))

    assert result.branches == {"donor_bracket_mismatch": 3, "no_cell": 2}
    assert len(result.warnings) == 1
    assert "2 row(s)" in result.warnings[0]


def test_fits_list_each_cell_with_mean_and_count() -> None:
    result = _bridge(_rows(), _context(_donors()))

    assert result.fits == {
        "cells": [
            {"sex": 1, "race3": 1, "WKSWORK2": 2, "mean": 16.0, "n": 3},
            {"sex": 1, "race3": 1, "WKSWORK2": 4, "mean": 43.6, "n": 5},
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


# --- impute_hours_aa_regression ---------------------------------------------

_DONOR_SCHEMA = {
    "sex": pl.Int8,
    "race3": pl.Int8,
    "WKSWORK2": pl.Int64,
    "weeks_worked": pl.Float64,
    "AHRSWORKT": pl.Int64,
    "full_time_self": pl.Boolean,
    "nilf": pl.Boolean,
    "usual_hours": pl.Float64,
    "weight": pl.Float64,
}


def _hours_donors(rows: list[tuple]) -> pl.DataFrame:
    """rows: (sex, race3, AHRSWORKT, full_time_self, nilf, usual_hours, weight)."""
    full = [(s, r, 3, 30.0, a, f, n, h, w) for s, r, a, f, n, h, w in rows]
    return pl.DataFrame(
        full,
        schema={k: _DONOR_SCHEMA[k] for k in _DONOR_SCHEMA},
        orient="row",
    )


def _targets(rows: list[tuple]) -> pl.DataFrame:
    """rows: (sex, race3, WKSWORK2, AHRSWORKT, full_time_self, nilf, year)."""
    return pl.DataFrame(
        {
            "survey_year": [r[6] for r in rows],
            "sex": [r[0] for r in rows],
            "race3": [r[1] for r in rows],
            "WKSWORK2": [r[2] for r in rows],
            "AHRSWORKT": [r[3] for r in rows],
            "full_time_self": [r[4] for r in rows],
            "nilf": [r[5] for r in rows],
            "usual_hours": [None] * len(rows),
        },
        schema={
            "survey_year": pl.Int64,
            "sex": pl.Int8,
            "race3": pl.Int8,
            "WKSWORK2": pl.Int64,
            "AHRSWORKT": pl.Int64,
            "full_time_self": pl.Boolean,
            "nilf": pl.Boolean,
            "usual_hours": pl.Float64,
        },
    )


def _hours(df: pl.DataFrame, donors: pl.DataFrame):
    return impute_hours_aa_regression(
        df, _context(donors), donor_key=KEY, first_observed_year=1976
    )


def _saturated_donors() -> pl.DataFrame:
    rows = []
    for sex, shift in ((1, 0.0), (2, 1.0)):
        rows += [
            (sex, 1, 40, True, False, 42.0 + shift, 1.0),
            (sex, 1, 40, True, False, 44.0 + shift, 3.0),  # (42 + 132) / 4 = 43.5
            (sex, 1, 20, False, False, 20.0 + shift, 2.0),
            (sex, 1, 20, False, False, 30.0 + shift, 2.0),  # 25
            (sex, 1, 5, False, False, 8.0 + shift, 1.0),  # base 1-14: 8
            (sex, 1, 30, False, True, 12.0 + shift, 1.0),  # nilf: hours 0
            (sex, 1, 30, False, True, 16.0 + shift, 1.0),  # 14
            (sex, 1, 30, True, True, 30.0 + shift, 1.0),  # 30
        ]
    return _hours_donors(rows)


def test_saturated_design_predicts_weighted_cell_means_for_both_sexes() -> None:
    # Each target row repeats one donor design cell; the cell's weighted mean is the answer.
    rows = [
        (sex, 1, 3, a, f, n, 1970)
        for sex in (1, 2)
        for a, f, n in [
            (40, True, False),
            (20, False, False),
            (5, False, False),
            (7, False, True),  # nilf: hours forced to 0 whatever AHRSWORKT says
            (7, True, True),
        ]
    ]
    result = _hours(_targets(rows), _saturated_donors())
    expected = [43.5, 25.0, 8.0, 14.0, 30.0]
    assert result.df["usual_hours"].to_list() == pytest.approx(
        expected + [e + 1 for e in expected]
    )
    assert result.df["_prov_hours_bridge_imputed"].to_list() == [True] * 10
    assert result.branches == {"clipped": 0, "missing_input": 0, "no_cell": 0}
    assert [c["n"] for c in result.fits["cells"]] == [8, 8]


def test_zero_variance_and_collinear_terms_are_omitted_and_warned() -> None:
    donors = _hours_donors(
        [
            (1, 1, 5, True, False, 10.0, 1.0),
            (1, 1, 5, True, False, 14.0, 1.0),  # base: 12
            (1, 1, 40, True, False, 30.0, 1.0),
            (1, 1, 40, True, False, 34.0, 3.0),  # (30 + 102) / 4 = 33
        ]
    )
    rows = [(1, 1, 3, 5, True, False, 1970), (1, 1, 3, 40, True, False, 1970)]
    result = _hours(_targets(rows), donors)
    assert result.df["usual_hours"].to_list() == pytest.approx([12.0, 33.0])
    fit = result.fits["cells"][0]
    named = {
        t for w in result.warnings for t in fit["coefficients"] if f"term {t} " in w
    }
    assert named == set(fit["omitted"])
    # hours40 is the only term that raises the rank; fulltime == constant,
    # hours40_fulltime == hours40, the rest are all zero.
    assert fit["omitted"] == [
        t for t in fit["coefficients"] if t not in ("hours40", "_cons")
    ]
    assert fit["coefficients"]["_cons"] == pytest.approx(12.0)
    assert fit["coefficients"]["hours40"] == pytest.approx(21.0)
    assert fit["coefficients"]["fulltime"] == 0.0
    assert any("sex=1, race3=1" in w and "hours60" in w for w in result.warnings)
    assert any("fulltime" in w and "hours40_fulltime" not in w for w in result.warnings)


def test_predictions_are_clipped_to_1_and_98_and_counted() -> None:
    donors = _hours_donors(
        [
            (1, 1, 5, False, False, 0.2, 1.0),
            (1, 1, 40, False, False, 120.0, 1.0),
            (1, 1, 20, False, False, 50.0, 1.0),
        ]
    )
    rows = [(1, 1, 3, a, False, False, 1970) for a in (5, 40, 20)]
    result = _hours(_targets(rows), donors)
    assert result.df["usual_hours"].to_list() == pytest.approx([1.0, 98.0, 50.0])
    assert result.branches["clipped"] == 2


def test_ahrsworkt_999_is_hours0_99_is_hours60_and_other_codes_above_99_are_null() -> (
    None
):
    donors = _hours_donors(
        [
            (1, 1, 10, False, False, 10.0, 1.0),  # base
            (1, 1, 999, False, False, 5.0, 1.0),  # hours0
            (1, 1, 99, False, False, 60.0, 1.0),  # hours60
            (1, 1, 150, False, False, 99.0, 1.0),  # invalid code: not a donor
            (1, 1, 150, False, True, 7.0, 1.0),  # nilf: hours 0, stays a donor
        ]
    )
    rows = [(1, 1, 3, a, False, False, 1970) for a in (999, 99, 150)]
    rows.append((1, 1, 3, 150, False, True, 1970))  # nilf target: imputed
    result = _hours(_targets(rows), donors)
    # Four donors saturate the four-term design, so the nilf target reproduces 7.0.
    assert result.df["usual_hours"].to_list() == [
        pytest.approx(5.0),
        pytest.approx(60.0),
        None,
        pytest.approx(7.0),
    ]
    assert result.df["_prov_hours_bridge_imputed"].to_list()[3] is True
    assert result.fits["cells"][0]["n"] == 4
    assert result.branches["missing_input"] == 1
    assert any("above 99" in w and "2 row" in w for w in result.warnings)


def test_hour_bins_edges() -> None:
    # One donor per bin in a saturated design: each prediction is its bin's value.
    bins = [
        (5, 10.0), (999, 11.0), (20, 12.0), (32, 13.0), (37, 14.0),
        (40, 15.0), (45, 16.0), (55, 17.0), (70, 18.0),
    ]  # fmt: skip
    donors = _hours_donors([(1, 1, a, False, False, h, 1.0) for a, h in bins])
    edges = {
        0: 11.0, 1: 10.0, 14: 10.0, 15: 12.0, 29: 12.0, 30: 13.0, 34: 13.0, 35: 14.0, 39: 14.0,
        40: 15.0, 41: 16.0, 48: 16.0, 49: 17.0, 59: 17.0, 60: 18.0,
    }  # fmt: skip
    rows = [(1, 1, 3, a, False, False, 1970) for a in edges]
    result = _hours(_targets(rows), donors)
    assert result.df["usual_hours"].to_list() == pytest.approx(list(edges.values()))


def test_nilf_with_null_ahrsworkt_is_imputed_with_zero_hours() -> None:
    # D-58: nilf has 0 hours whatever AHRSWORKT; a nilf, non-fulltime donor cell gives 14.
    # The extra nilf donor with null AHRSWORKT stays in the fit: (12 + 16 + 20) / 3 = 16.
    donors = pl.concat(
        [_saturated_donors(), _hours_donors([(1, 1, None, False, True, 20.0, 1.0)])]
    )
    rows = [(1, 1, 3, None, False, True, 1970)]
    result = _hours(_targets(rows), donors)
    assert result.df["usual_hours"].to_list() == pytest.approx([16.0])
    assert result.df["_prov_hours_bridge_imputed"].to_list() == [True]
    assert result.branches["missing_input"] == 0
    assert [c["n"] for c in result.fits["cells"]] == [9, 8]


def test_wkswork2_0_and_9_not_imputed_and_null_input_is_missing() -> None:
    donors = _saturated_donors()
    rows = [
        (1, 1, 0, 40, True, False, 1970),  # WKSWORK2 0
        (1, 1, None, 40, True, False, 1970),
        (1, 1, 3, 40, None, False, 1970),  # null full_time_self
        (1, 1, 3, 40, True, None, 1970),  # null nilf
        (1, 1, 3, None, True, False, 1970),  # null AHRSWORKT
        (1, 1, 3, 40, True, False, 1976),  # observed year
        (None, 1, 3, 40, True, False, 1970),  # no cell
        (1, 1, 3, 40, True, False, 1970),
    ]
    df = _targets(rows).with_columns(
        usual_hours=pl.Series([7.0, 8.0, None, None, None, 9.0, None, None])
    )
    result = _hours(df, donors)
    assert result.df["usual_hours"].to_list() == [
        7.0,
        8.0,
        None,
        None,
        None,
        9.0,
        None,
        pytest.approx(43.5),
    ]
    assert result.df["_prov_hours_bridge_imputed"].to_list() == [False] * 7 + [True]
    assert result.branches["missing_input"] == 3
    assert result.branches["no_cell"] == 1
    assert any("no donor cell" in w for w in result.warnings)


def test_hours_pre_1976_without_donors_raises_and_later_years_do_not() -> None:
    df = _targets([(1, 1, 3, 40, True, False, 1970)])
    with pytest.raises(ValueError, match="no donor frame"):
        impute_hours_aa_regression(
            df, _context(), donor_key=KEY, first_observed_year=1976
        )
    later = df.with_columns(survey_year=pl.lit(1980))
    result = impute_hours_aa_regression(
        later, _context(), donor_key=KEY, first_observed_year=1976
    )
    assert result.df["_prov_hours_bridge_imputed"].to_list() == [False]
