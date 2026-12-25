"""cps_wages_weekly and cps_wages_hourly against D-67."""

from math import log

import pytest
from conftest import render_model

SAMPLE = "int_cps_wage_sample"
WEEKLY = "cps_wages_weekly"
HOURLY = "cps_wages_hourly"


@pytest.fixture
def cells(build_models):
    """The mart's rows as dicts, in cell order."""

    def read(mart, rows, **overrides):
        con = build_models(rows, SAMPLE, mart, **overrides)
        result = con.execute(f"select * from {mart} order by all")
        names = [column[0] for column in result.description]
        return [dict(zip(names, row, strict=True)) for row in result.fetchall()]

    return read


def test_weekly_means(cells):
    rows = [
        {"wage_real_wk": 500.0, "wgt_wks": 10.0, "wgt_hrs": 3.0},
        {"wage_real_wk": 1000.0, "wgt_wks": 30.0, "wgt_hrs": 1.0},
    ]

    (cell,) = cells(WEEKLY, rows)

    assert cell == {
        "income_year": 1989,
        "sex": 1,
        "educ_group": 2,
        "educ_scheme": "cps_educ_educ4",
        "pexp_bin": 10,
        "wage_real_wk_mean": pytest.approx(875.0),
        "ln_wage_real_wk_mean": pytest.approx((10 * log(500) + 30 * log(1000)) / 40),
        "n_obs": 2,
        "weight_sum": pytest.approx(40.0),
    }


def test_hourly_means(cells):
    rows = [
        {"wage_real_hr": 10.0, "wgt_hrs": 1.0, "wgt_wks": 30.0},
        {"wage_real_hr": 20.0, "wgt_hrs": 3.0, "wgt_wks": 10.0},
    ]

    (cell,) = cells(HOURLY, rows)

    assert cell == {
        "income_year": 1989,
        "sex": 1,
        "educ_group": 2,
        "educ_scheme": "cps_educ_educ4",
        "pexp_bin": 10,
        "wage_real_hr_mean": pytest.approx(17.5),
        "ln_wage_real_hr_mean": pytest.approx((log(10) + 3 * log(20)) / 4),
        "n_obs": 2,
        "weight_sum": pytest.approx(4.0),
    }


@pytest.mark.parametrize(
    ("mart", "column", "expected"),
    [
        # (30 * 500 + 10 * 1000) / 40
        (WEEKLY, "wage_real_wk_mean", 625.0),
        # (30 * 10 + 10 * 20) / 40
        (HOURLY, "wage_real_hr_mean", 12.5),
    ],
)
def test_person_weights(cells, mart, column, expected):
    rows = [
        {"wage_real_wk": 500.0, "wage_real_hr": 10.0, "weight": 30.0},
        {"wage_real_wk": 1000.0, "wage_real_hr": 20.0, "weight": 10.0},
    ]

    (cell,) = cells(mart, rows, cps_weights="person")

    assert cell[column] == pytest.approx(expected)
    assert cell["weight_sum"] == pytest.approx(40.0)


@pytest.mark.parametrize(
    ("mart", "low_wage_flag", "column", "expected"),
    [
        (WEEKLY, "wage_low_wk_km", "wage_real_wk_mean", 500.0),
        (HOURLY, "wage_low_hr_km", "wage_real_hr_mean", 12.5),
    ],
)
def test_row_outside_the_sample_does_not_count(
    cells, mart, low_wage_flag, column, expected
):
    outside = {"wage_real_wk": 50.0, "wage_real_hr": 1.0, low_wage_flag: True}

    (cell,) = cells(mart, [{}, outside])

    assert (cell[column], cell["n_obs"]) == (pytest.approx(expected), 1)


# D-83: the sample reaches 48 years, the ten-year bins stop below 40
@pytest.mark.parametrize("mart", [WEEKLY, HOURLY])
def test_row_from_40_years_adds_no_cell(cells, mart):
    result = cells(mart, [{"pexp": 39.0}, {"pexp": 40.0}])

    assert [(cell["pexp_bin"], cell["n_obs"]) for cell in result] == [(30, 1)]


@pytest.mark.parametrize(
    ("rounding", "pexp_bin"), [("nearest", 10), ("floor", 0)], ids=["nearest", "floor"]
)
def test_row_at_half_a_year_below_10(cells, rounding, pexp_bin):
    result = cells(WEEKLY, [{"pexp": 9.5}], cps_experience_rounding=rounding)

    assert [(cell["pexp_bin"], cell["n_obs"]) for cell in result] == [(pexp_bin, 1)]


@pytest.mark.parametrize("mart", [WEEKLY, HOURLY, "cps_labor_supply"])
def test_mart_carries_the_scheme_of_its_rows(cells, mart):
    (cell,) = cells(mart, [{"educ_scheme": "cps_educ_educ5", "educ_group": 5}])

    assert (cell["educ_group"], cell["educ_scheme"]) == (5, "cps_educ_educ5")


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([{}, {"survey_year": 1991}], []),
        (
            [
                {},
                {"survey_year": 1992},
                {"survey_year": 1991, "educ_scheme": "cps_educ_educ5"},
                {"survey_year": 2000, "educ_scheme": "cps_educ_educ5"},
            ],
            [("cps_educ_educ4", 1990, 1992), ("cps_educ_educ5", 1991, 2000)],
        ),
        (
            [{}, {"survey_year": 1993, "educ_scheme": None}],
            [("cps_educ_educ4", 1990, 1990), (None, 1993, 1993)],
        ),
    ],
    ids=["one_scheme", "two_schemes", "scheme_and_null"],
)
def test_one_educ_scheme(build_models, rows, expected):
    con = build_models(rows)

    result = con.execute(render_model("cps_one_educ_scheme")).fetchall()

    assert sorted(result, key=lambda row: row[1]) == expected


@pytest.mark.parametrize("mart", [WEEKLY, HOURLY])
def test_one_row_per_non_empty_cell(cells, mart):
    rows = [
        {},
        {},
        {"survey_year": 1991, "income_year": 1990},
        {"sex": 2},
        {"educ_group": 4},
        {"pexp": 30.0},
    ]

    result = cells(mart, rows)

    keys = ("income_year", "sex", "educ_group", "pexp_bin", "n_obs")
    assert [tuple(cell[key] for key in keys) for cell in result] == [
        (1989, 1, 2, 10, 2),
        (1989, 1, 2, 30, 1),
        (1989, 1, 4, 10, 1),
        (1989, 2, 2, 10, 1),
        (1990, 1, 2, 10, 1),
    ]
