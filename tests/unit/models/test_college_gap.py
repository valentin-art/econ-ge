"""`college_gap` on hand-computed cells (D-74, D-81, D-87)."""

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
    return run({"wages": _wages(*rows)}, **PARAMS | {"college": list(college)})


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


@pytest.mark.parametrize(
    # Mean shares: HS .3125/.1875 by sex, college the reverse, so own weights are
    # 5/8, 3/8 and 3/8, 5/8: 1.9375 - 1.375. Common cells are .5/.5: 1.85 - 1.5.
    ("cell_shares", "gap"),
    [("own", 0.5625), ("common", 0.35)],
)
def test_own_shares_keep_each_groups_sex_mix(cell_shares, gap):
    wages = {(1, HS): 1.0, (1, COLLEGE): 1.5, (2, HS): 2.0, (2, COLLEGE): 2.2}
    sizes = {2000: [30.0, 10.0, 10.0, 30.0], 2001: [20.0, 20.0, 20.0, 20.0]}
    rows = [
        (year, sex, code, A, size, ln_wage)
        for year, by_cell in sizes.items()
        for ((sex, code), ln_wage), size in zip(wages.items(), by_cell, strict=True)
    ]

    tables, _ = run({"wages": _wages(*rows)}, **PARAMS, cell_shares=cell_shares)

    # gap_raw is the year's own under both: 2.025 - 1.25, then 1.85 - 1.5.
    assert_frame_equal(
        tables["college_gap"],
        _table((2000, gap, 0.775, 0), (2001, gap, 0.35, 0)),
        check_exact=False,
    )


@pytest.mark.parametrize("cell_shares", ["common", "own"])
def test_equal_mixes_give_one_gap_under_both_settings(cell_shares):
    data = {
        "wages": _wages(
            (2000, 1, HS, A, 10.0, 1.0),
            (2000, 1, COLLEGE, A, 20.0, 1.2),
            (2000, 1, HS, B, 30.0, 1.0),
            (2000, 1, COLLEGE, B, 60.0, 1.6),
        )
    }

    tables, _ = run(data, **PARAMS, cell_shares=cell_shares)

    # .25 * .2 + .75 * .6
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([0.5])


def test_own_shares_count_an_absent_row_as_zero():
    data = {
        "wages": _wages(
            (2000, 1, HS, A, 25.0, 1.0),
            (2000, 1, COLLEGE, A, 25.0, 1.2),
            (2000, 1, HS, B, 25.0, 1.0),
            (2000, 1, COLLEGE, B, 25.0, 1.6),
            (2001, 1, HS, A, 25.0, 1.0),
            (2001, 1, COLLEGE, A, 150.0, 1.2),
            (2001, 1, HS, B, 25.0, 1.0),
        )
    }

    tables, _ = run(data, **PARAMS, cell_shares="own")

    # College shares of the whole year: A (.25 + .75) / 2, B (.25 + 0) / 2, so .8/.2:
    # 1.28 - 1. Within college they would be .75/.25.
    # Only A is left in 2001.
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([0.28, 0.2])
    assert tables["college_gap"]["n_missing_cells"].to_list() == [0, 1]


def test_own_shares_weight_each_college_code_by_its_own_cell():
    tables, _ = run(
        {"wages": _wages(*[(2000, *row) for row in TWO_CELLS])},
        **PARAMS | {"college": [COLLEGE, POST]},
        cell_shares="own",
    )

    # (30 * 1.4 + 10 * 1.8 + 10 * 1.2 + 30 * 2) / 80 - 1
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([0.65])


def test_own_shares_come_from_the_hours_of_the_weight_years():
    supply = _supply(*_uneven_hours(2000), (2001, 1, COLLEGE, 10, 500.0))
    data = {"wages": _wages(*_even_wages(2000)), "supply": supply}

    tables, _ = run(
        data,
        **PARAMS,
        weights="hours",
        weight_years=[2000, 2000],
        cell_shares="own",
    )

    # College hours .8/.2, high school 2/3, 1/3: .8 * 1.2 + .2 * 1.6 - 1.
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([0.28])


def _wages(*rows):
    """`rows` are (income_year, sex, educ_group, pexp_bin, weight_sum, ln_wage)."""
    columns = ["income_year", "sex", "educ_group", "pexp_bin", "weight_sum", "ln_wage"]
    return pl.DataFrame(list(rows), schema=columns, orient="row")


def _supply(*rows):
    """`rows` are (income_year, sex, educ_group, pexp_year, hours_total)."""
    columns = ["income_year", "sex", "educ_group", "pexp_year", "hours_total"]
    return pl.DataFrame(list(rows), schema=columns, orient="row")


# Equal wage weights, so .5/.5; college premium .2 in A and .6 in B.
def _even_wages(year):
    return [
        (year, 1, HS, A, 10.0, 1.0),
        (year, 1, COLLEGE, A, 10.0, 1.2),
        (year, 1, HS, B, 10.0, 1.0),
        (year, 1, COLLEGE, B, 10.0, 1.6),
    ]


# Experience 0 and 9 are bin A (hours 300), 10 and 19 are bin B (100): .75/.25.
def _uneven_hours(year):
    return [
        (year, 1, HS, 0, 100.0),
        (year, 1, COLLEGE, 9, 200.0),
        (year, 1, HS, 10, 50.0),
        (year, 1, COLLEGE, 19, 50.0),
    ]


def test_hours_weights_replace_the_wage_weights_but_not_in_gap_raw():
    data = {
        "wages": _wages(*_even_wages(2000)),
        "supply": _supply(*_uneven_hours(2000)),
    }

    tables, _ = run(data, **PARAMS, weights="hours")

    # .75 * .2 + .25 * .6; gap_raw stays .5 * .2 + .5 * .6.
    assert_frame_equal(
        tables["college_gap"], _table((2000, 0.3, 0.4, 0)), check_exact=False
    )


def test_hours_of_later_years_weight_an_earlier_wage_year():
    data = {
        "wages": _wages(*_even_wages(1961), *_even_wages(1963)),
        "supply": _supply(*_uneven_hours(1963)),
    }

    tables, _ = run(data, **PARAMS, weights="hours")

    assert tables["college_gap"]["income_year"].to_list() == [1961, 1963]
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([0.3, 0.3])


ROWS_2001 = [
    (2001, 1, HS, A, 25.0, 1.0),
    (2001, 1, COLLEGE, A, 25.0, 1.3),
    (2001, 1, HS, B, 25.0, 1.5),
    (2001, 1, COLLEGE, B, 25.0, 2.1),
]


@pytest.mark.parametrize(
    ("weight_years", "gaps"),
    [
        # 2000 alone: .3/.7. 2001 alone: .5/.5. Both: .4/.6, as with null.
        ([2000, 2000], [0.41, 0.51]),
        ([2001, 2001], [0.35, 0.45]),
        ([2000, 2001], [0.38, 0.48]),
    ],
)
def test_weight_years_bounds_the_years_averaged(weight_years, gaps):
    data = {"wages": _wages(*ROWS_2000, *ROWS_2001)}

    tables, _ = run(data, **PARAMS, weight_years=weight_years)

    assert tables["college_gap"]["gap"].to_list() == pytest.approx(gaps)


@pytest.mark.parametrize(
    # Bin A and B shares: .75/.25 in 2000, .25/.75 in 2001, .5/.5 over both.
    ("weight_years", "gap"),
    [([2000, 2000], 0.3), ([2001, 2001], 0.5), (None, 0.4)],
)
def test_weight_years_applies_to_hours(weight_years, gap):
    supply = _supply(
        *_uneven_hours(2000),
        (2001, 1, HS, 0, 50.0),
        (2001, 1, COLLEGE, 0, 50.0),
        (2001, 1, HS, 10, 150.0),
        (2001, 1, COLLEGE, 10, 150.0),
    )
    data = {"wages": _wages(*_even_wages(2000)), "supply": supply}

    tables, _ = run(data, **PARAMS, weights="hours", weight_years=weight_years)

    assert tables["college_gap"]["gap"].to_list() == pytest.approx([gap])


def _cells(pexp_by_code):
    """Wage cells: high school earns 1.0, college 1.0 + experience / 100."""
    rows = [
        (year, 1, code, 1, pexp, 1.0 + (pexp / 100 if code == COLLEGE else 0), 1.0)
        for year in (2000, 2001)
        for code, years in pexp_by_code.items()
        for pexp in years
    ]
    columns = ["income_year", "sex", "educ_group", "race3", "pexp_year"]
    return pl.DataFrame(
        rows, schema=[*columns, "ln_wage_cell", "weight_sum_wk"], orient="row"
    )


PREDICTED = PARAMS | {
    "ln_column": "ln_wage_cell",
    "wage_method": "predicted",
    "weight_column": "weight_sum_wk",
    "quartic_groups": [[HS], [COLLEGE]],
}


@pytest.mark.parametrize(
    # 39: bins 0..30 average .25 and (5/8, 1/8, 1/8, 1/8) over the two years.
    # 48: the 2001 hours at 40+ are half of its year, bin 40 averages .25.
    ("max_experience", "gap"),
    [(39, 0.1625), (48, 0.24375)],
)
def test_only_48_counts_the_fifth_experience_group(max_experience, gap):
    years = [0, 5, 15, 25, 35, 45]
    hours = {2000: [100, 100, 100, 100], 2001: [500, 100, 100, 100, 800]}
    supply = _supply(
        *[
            (year, 1, code, pexp, total / 2)
            for year, totals in hours.items()
            for pexp, total in zip([5, 15, 25, 35, 45], totals, strict=False)
            for code in (HS, COLLEGE)
        ]
    )
    data = {"wages": _cells({HS: years, COLLEGE: years}), "supply": supply}

    tables, diagnostics = run(
        data, **PREDICTED, weights="hours", max_experience=max_experience
    )

    # The premium is pexp / 100 at the middle of each bin: .05, .15, .25, .35, .45.
    assert tables["college_gap"]["gap"].to_list() == pytest.approx([gap, gap])
    assert diagnostics["n_missing_cells"] == 0


@pytest.mark.parametrize(
    # Cells .5, .2, .2, .1 (`common`) or college's own .3, .1, .1; no one in 30:
    # (.025 + .03 + .05) / .9 and (.015 + .015 + .025) / .5.
    ("cell_shares", "gap"),
    [("common", 7 / 60), ("own", 0.11)],
)
def test_a_predicted_bin_without_college_workers_is_left_out_of_college(
    cell_shares, gap
):
    data = {"wages": _cells({HS: [0, 5, 15, 25, 35], COLLEGE: [0, 2, 5, 15, 25]})}

    tables, diagnostics = run(data, **PREDICTED, cell_shares=cell_shares)

    assert tables["college_gap"]["gap"].to_list() == pytest.approx([gap] * 2)
    assert diagnostics["n_missing_cells"] == 2


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"wage_method": "regression"}, "wage_method must be"),
        ({"weights": "persons"}, "weights must be"),
        ({"cell_shares": "joint"}, "cell_shares must be"),
        ({"max_experience": 40}, "must be 39 or 48"),
        ({"max_experience": 48}, "needs wage_method predicted"),
        ({"weights": "hours"}, "'supply'"),
        ({"weight_years": [1999, 2000]}, r"years \[1999\]"),
        ({"weight_years": [2000, 2002]}, r"years \[2001, 2002\]"),
        ({"weight_years": [2000, 1999]}, "empty"),
        ({"wage_method": "predicted"}, "quartic_groups"),
        (
            {"wage_method": "predicted", "weight_column": "weight_sum"},
            "quartic_groups",
        ),
        (
            {"wage_method": "predicted", "quartic_groups": [[HS], [COLLEGE]]},
            "weight_column",
        ),
    ],
)
def test_bad_settings_raise(settings, message):
    with pytest.raises(ValueError, match=message):
        run({"wages": _wages(*ROWS_2000)}, **PARAMS, **settings)


def test_shipped_yaml_loads():
    spec = load_model_spec(CONFIG)

    assert spec.run_name == "college_gap"
    assert spec.fn is run
    assert spec.inputs == {"wages": "cps_wage_cells", "supply": "cps_labor_supply"}
    assert spec.schemes == {"educ_scheme": "cps_educ_educ5"}
    assert spec.params == {
        "ln_column": "ln_wage_real_wk_mean",
        "college": [4, 5],
        "high_school": 2,
        "wage_method": "predicted",
        "weight_column": "weight_sum_wk",
        "quartic_groups": [[1], [2], [3], [4], [5]],
        "weights": "hours",
        "weight_years": None,
        "cell_shares": "own",
        "max_experience": 39,
    }
