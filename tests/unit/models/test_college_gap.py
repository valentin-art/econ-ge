"""`college_gap` on hand-computed cells (D-74)."""

from pathlib import Path

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from src.models.college_gap import run
from src.pipelines.model_pipeline import load_model_spec

CONFIG = Path(__file__).parents[3] / "config" / "models" / "college_gap.yaml"
PARAMS = {"ln_column": "ln_wage", "college": 4, "high_school": 2}
HS, COLLEGE = 2, 4
A, B = 0, 10


def _run(*rows):
    """`rows` are (income_year, sex, educ_group, pexp_bin, weight_sum, ln_wage)."""
    columns = ["income_year", "sex", "educ_group", "pexp_bin", "weight_sum", "ln_wage"]
    wages = pl.DataFrame(list(rows), schema=columns, orient="row")
    return run({"wages": wages}, **PARAMS)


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


def test_shipped_yaml_loads():
    spec = load_model_spec(CONFIG)

    assert spec.run_name == "college_gap"
    assert spec.fn is run
    assert spec.inputs == {"wages": "cps_wages_weekly"}
    assert spec.schemes == {"educ_scheme": "cps_educ_educ4"}
    assert spec.params == {
        "ln_column": "ln_wage_real_wk_mean",
        "college": 4,
        "high_school": 2,
    }
