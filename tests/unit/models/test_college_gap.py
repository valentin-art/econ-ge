"""`college_gap` on hand-computed cells (D-74, D-81)."""

from pathlib import Path

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from src.models.college_gap import run
from src.pipelines.model_pipeline import load_model_spec

CONFIG = Path(__file__).parents[3] / "config" / "models" / "college_gap.yaml"
PARAMS = {"ln_column": "ln_wage", "college": [4], "high_school": 2}
HS, COLLEGE, POST = 2, 4, 5
A, B = 0, 10


def _run(*rows, college=(COLLEGE,)):
    """`rows` are (income_year, sex, educ_group, pexp_bin, weight_sum, ln_wage)."""
    columns = ["income_year", "sex", "educ_group", "pexp_bin", "weight_sum", "ln_wage"]
    wages = pl.DataFrame(list(rows), schema=columns, orient="row")
    return run({"wages": wages}, **PARAMS | {"college": list(college)})


def _table(*rows):
    return pl.DataFrame(
        list(rows),
        schema=["income_year", "gap", "gap_raw", "n_missing_cells"],
        orient="row",
    )


# Cell shares are .3/.7 in 2000 and .5/.5 in 2001, so the fixed weights are .4/.6.
ROWS_2000 = [
    (2000, 1, HS, A, 10.0, 1.0),
    (2000, 1, COLLEGE, A, 20.0, 1.2),
    (2000, 1, HS, B, 50.0, 1.5),
    (2000, 1, COLLEGE, B, 20.0, 2.0),
]


def test_gap_uses_weights_averaged_over_years_and_education():
    rows_2001 = [
        (2001, 1, HS, A, 25.0, 1.0),
        (2001, 1, COLLEGE, A, 25.0, 1.3),
        (2001, 1, HS, B, 25.0, 1.5),
        (2001, 1, COLLEGE, B, 25.0, 2.1),
    ]

    tables, diagnostics = _run(*rows_2001, *ROWS_2000)

    assert list(tables) == ["college_gap"]
    assert_frame_equal(
        tables["college_gap"],
        _table(
            # .4 * .2 + .6 * .5; 1.6 - 85/60
            (2000, 0.38, 1.6 - 85 / 60, 0),
            # .4 * .3 + .6 * .6; equal weights: 1.7 - 1.25
            (2001, 0.48, 0.45, 0),
        ),
    )
    assert diagnostics == {"n_years": 2, "n_missing_cells": 0}


def test_missing_cell_rescales_that_groups_weights_and_is_counted():
    rows_2001 = [
        (2001, 1, HS, A, 25.0, 1.1),
        (2001, 1, COLLEGE, A, 25.0, 1.4),
        (2001, 1, HS, B, 25.0, 1.6),
        # Keeps the cell's share; college has no row in B.
        (2001, 1, 1, B, 25.0, 0.5),
    ]

    tables, diagnostics = _run(*ROWS_2000, *rows_2001)

    # 1.4 - (.4 * 1.1 + .6 * 1.6); 1.4 - 1.35
    assert_frame_equal(
        tables["college_gap"].filter(income_year=2001),
        _table((2001, 0.0, 0.05, 1)),
        check_exact=False,
        abs_tol=1e-12,
    )
    assert diagnostics == {"n_years": 2, "n_missing_cells": 1}


def test_a_null_wage_cell_counts_as_missing_but_keeps_its_share():
    rows_2001 = [
        (2001, 1, HS, A, 25.0, 1.1),
        (2001, 1, COLLEGE, A, 25.0, 1.4),
        (2001, 1, HS, B, 25.0, 1.6),
        (2001, 1, COLLEGE, B, 25.0, None),
    ]

    tables, diagnostics = _run(*ROWS_2000, *rows_2001)

    # Shares of 2001 stay .5/.5. 1.4 - (.4 * 1.1 + .6 * 1.6); 1.4 - 1.35
    assert_frame_equal(
        tables["college_gap"].filter(income_year=2001),
        _table((2001, 0.0, 0.05, 1)),
        check_exact=False,
        abs_tol=1e-12,
    )
    assert diagnostics == {"n_years": 2, "n_missing_cells": 1}


def test_weights_are_shares_of_the_whole_year_not_of_one_sex():
    # Sex shares of the year: .2/.8 in 2000, .6/.4 in 2001, so .4/.6 fixed.
    tables, _ = _run(
        (2000, 1, HS, A, 10.0, 1.0),
        (2000, 1, COLLEGE, A, 10.0, 1.5),
        (2000, 2, HS, A, 30.0, 2.0),
        (2000, 2, COLLEGE, A, 50.0, 2.2),
        (2001, 1, HS, A, 30.0, 1.0),
        (2001, 1, COLLEGE, A, 30.0, 1.1),
        (2001, 2, HS, A, 20.0, 2.0),
        (2001, 2, COLLEGE, A, 20.0, 2.6),
    )

    # .4 * .5 + .6 * .2 and .4 * .1 + .6 * .6
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([0.32, 0.40])


def test_a_cell_absent_from_a_year_has_a_zero_share_in_it():
    tables, diagnostics = _run(
        (2000, 1, HS, A, 25.0, 1.0),
        (2000, 1, COLLEGE, A, 25.0, 1.2),
        (2000, 1, HS, B, 25.0, 1.0),
        (2000, 1, COLLEGE, B, 25.0, 1.6),
        (2001, 1, HS, A, 50.0, 1.0),
        (2001, 1, COLLEGE, A, 50.0, 1.3),
    )

    # A = (.5 + 1) / 2, B = .25: .75 * .2 + .25 * .6; in 2001 only A is left.
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([0.30, 0.30])
    assert tables["college_gap"]["n_missing_cells"].to_list() == [0, 2]
    assert diagnostics["n_missing_cells"] == 2


@pytest.mark.parametrize("present", [HS, COLLEGE])
def test_a_year_without_one_group_raises(present):
    with pytest.raises(ValueError, match=r"\[2001\]"):
        _run(*ROWS_2000, (2001, 1, present, A, 25.0, 1.0))


def test_a_year_with_only_null_wages_raises():
    with pytest.raises(ValueError, match=r"\[2001\]"):
        _run(
            *ROWS_2000,
            (2001, 1, HS, A, 25.0, None),
            (2001, 1, COLLEGE, A, 25.0, None),
        )


def test_college_codes_are_joined_at_shares_averaged_over_years():
    tables, _ = _run(
        (2000, 1, HS, A, 50.0, 1.0),
        (2000, 1, COLLEGE, A, 30.0, 1.4),
        (2000, 1, POST, A, 10.0, 1.8),
        (2001, 1, HS, A, 50.0, 1.0),
        (2001, 1, COLLEGE, A, 20.0, 1.5),
        (2001, 1, POST, A, 20.0, 2.0),
        college=[COLLEGE, POST],
    )

    # Mean shares 25/90 and 15/90, so .625/.375. gap: .625 * 1.4 + .375 * 1.8 - 1 and
    # .625 * 1.5 + .375 * 2 - 1; gap_raw: (42 + 18) / 40 - 1 and (30 + 40) / 40 - 1.
    assert_frame_equal(
        tables["college_gap"],
        _table((2000, 0.55, 0.50, 0), (2001, 0.6875, 0.75, 0)),
    )


# Cell weights 80/240 and 160/240; college shares .75/.25 in A and .25/.75 in B.
TWO_CELLS = [
    (1, HS, A, 40.0, 1.0),
    (1, COLLEGE, A, 30.0, 1.4),
    (1, POST, A, 10.0, 1.8),
    (1, HS, B, 120.0, 1.0),
    (1, COLLEGE, B, 10.0, 1.2),
    (1, POST, B, 30.0, 2.0),
]


def test_college_shares_are_fixed_inside_each_cell():
    tables, _ = _run(*[(2000, *row) for row in TWO_CELLS], college=[COLLEGE, POST])

    # A = 1.5, B = 1.8: 1.5 / 3 + 1.8 * 2 / 3 - 1. One overall .5/.5 share gives .6.
    # gap_raw: (42 + 18 + 12 + 60) / 80 - 1.
    assert_frame_equal(tables["college_gap"], _table((2000, 0.7, 0.65, 0)))


def test_a_null_wage_college_code_keeps_its_share_and_is_counted():
    rows_2001 = [(2001, *row) for row in TWO_CELLS[:-1]]

    tables, diagnostics = _run(
        *[(2000, *row) for row in TWO_CELLS],
        *rows_2001,
        (2001, 1, POST, B, 30.0, None),
        college=[COLLEGE, POST],
    )

    # Weights 1/4, 1/12, 1/6 are left: (.35 + .15 + .2) / .5 - 1; (42 + 18 + 12) / 50 - 1.
    assert_frame_equal(
        tables["college_gap"].filter(income_year=2001),
        _table((2001, 0.4, 0.44, 1)),
    )
    assert diagnostics["n_missing_cells"] == 1


def test_an_absent_college_row_has_a_zero_share_in_its_year():
    # B has no post-college row in 2001; its high school keeps the year's total at 240.
    rows_2001 = [(2001, *row) for row in TWO_CELLS[:3]]

    tables, diagnostics = _run(
        *[(2000, *row) for row in TWO_CELLS],
        *rows_2001,
        (2001, 1, HS, B, 150.0, 1.0),
        (2001, 1, COLLEGE, B, 10.0, 1.2),
        college=[COLLEGE, POST],
    )

    # x 480: A 60 and 20, B 20 and 30, cells 160 and 320, so B splits .4/.6.
    # 2000: 1.5 / 3 + (.4 * 1.2 + .6 * 2) * 2 / 3 - 1 = .62.
    # 2001: (1.5 / 3 + 1.2 * 4 / 15) / (1 / 3 + 4 / 15) - 1 = 11 / 30.
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([0.62, 11 / 30])
    assert tables["college_gap"]["n_missing_cells"].to_list() == [0, 1]
    assert diagnostics["n_missing_cells"] == 1


@pytest.mark.parametrize("absent", [HS, COLLEGE, POST])
def test_a_year_without_one_code_raises_naming_it(absent):
    rows = [(1, code, A, 25.0, 1.0) for code in (HS, COLLEGE, POST)]

    with pytest.raises(ValueError, match=rf"educ_group {absent} in \[2001\]"):
        _run(
            *[(2000, *row) for row in rows],
            *[(2001, *row) for row in rows if row[1] != absent],
            college=[COLLEGE, POST],
        )


@pytest.mark.parametrize("college", [[], [COLLEGE, COLLEGE]])
def test_college_must_list_distinct_codes(college):
    with pytest.raises(ValueError, match="distinct codes"):
        _run(*ROWS_2000, college=college)


def test_shipped_yaml_loads():
    spec = load_model_spec(CONFIG)

    assert spec.run_name == "college_gap"
    assert spec.fn is run
    assert spec.inputs == {"wages": "cps_wages_weekly"}
    assert spec.schemes == {"educ_scheme": "cps_educ_educ5"}
    assert spec.params == {
        "ln_column": "ln_wage_real_wk_mean",
        "college": [4, 5],
        "high_school": 2,
    }
