"""cps_wage_cells against D-83."""

from math import log

import pytest

SAMPLE = "int_cps_wage_sample"
CELLS = "cps_wage_cells"
WEEKLY = "cps_wages_weekly"


@pytest.fixture
def read(build_models):
    """The rows of the mart built last, as dicts in cell order."""

    def run(rows, *marts, **overrides):
        con = build_models(rows, SAMPLE, *marts, **overrides)
        result = con.execute(f"select * from {marts[-1]} order by all")
        names = [column[0] for column in result.description]
        return [dict(zip(names, row, strict=True)) for row in result.fetchall()]

    return run


def test_weighted_means_of_logs(read):
    rows = [
        {"wage_real_wk": 500.0, "wage_real_hr": 10.0, "wgt_wks": 10.0, "wgt_hrs": 3.0},
        {"wage_real_wk": 1000.0, "wage_real_hr": 20.0, "wgt_wks": 30.0, "wgt_hrs": 1.0},
    ]

    (cell,) = read(rows, CELLS)

    assert cell == {
        "income_year": 1989,
        "sex": 1,
        "educ_group": 2,
        "educ_scheme": "cps_educ_educ4",
        "race3": 1,
        "pexp_year": 15,
        "ln_wage_real_wk_mean": pytest.approx((10 * log(500) + 30 * log(1000)) / 40),
        "n_obs_wk": 2,
        "weight_sum_wk": pytest.approx(40.0),
        "ln_wage_real_hr_mean": pytest.approx((3 * log(10) + log(20)) / 4),
        "n_obs_hr": 2,
        "weight_sum_hr": pytest.approx(4.0),
    }


def test_race_and_single_years_stay_apart(read):
    rows = [{}, {"race3": 2}, {"pexp": 16.83}]

    result = read(rows, CELLS)

    assert [(c["race3"], c["pexp_year"], c["n_obs_wk"]) for c in result] == [
        (1, 15, 1),
        (1, 16, 1),
        (2, 15, 1),
    ]


@pytest.mark.parametrize(
    ("low_wage_flag", "empty", "filled"),
    [("wage_low_wk_km", "wk", "hr"), ("wage_low_hr_km", "hr", "wk")],
)
def test_row_in_one_sample_only(read, low_wage_flag, empty, filled):
    (cell,) = read([{low_wage_flag: True}], CELLS)

    assert cell[f"ln_wage_real_{empty}_mean"] is None
    assert cell[f"weight_sum_{empty}"] is None
    assert cell[f"n_obs_{empty}"] == 0
    assert cell[f"n_obs_{filled}"] == 1


def test_row_in_no_sample_adds_no_cell(read):
    # hours only, and a null race3 row, whose pexp is null too (D-55)
    rows = [
        {"_prov_wage_allocation_allocated": True},
        {"race3": None, "pexp": None},
    ]

    assert read(rows, CELLS) == []


def test_cells_reproduce_the_weekly_mart(build_models):
    rows = [
        {"wage_real_wk": 500.0, "wgt_wks": 10.0},
        {"wage_real_wk": 1000.0, "wgt_wks": 30.0, "race3": 2},
        {"wage_real_wk": 2000.0, "wgt_wks": 20.0, "pexp": 16.83},
        {"wage_real_wk": 4000.0, "wgt_wks": 5.0, "pexp": 40.0},
    ]
    con = build_models(rows, SAMPLE, CELLS, WEEKLY)

    rebuilt = con.execute(f"""
        select
            10 * (pexp_year // 10) as pexp_bin,
            sum(weight_sum_wk * ln_wage_real_wk_mean) / sum(weight_sum_wk),
            sum(n_obs_wk),
            sum(weight_sum_wk)
        from {CELLS}
        where pexp_year < 40 and n_obs_wk > 0
        group by all
    """).fetchall()
    weekly = con.execute(
        f"select pexp_bin, ln_wage_real_wk_mean, n_obs, weight_sum from {WEEKLY}"
    ).fetchall()

    mean = (10 * log(500) + 30 * log(1000) + 20 * log(2000)) / 60
    expected = (10, pytest.approx(mean), 3, pytest.approx(60.0))
    assert rebuilt == [expected]
    assert weekly == [expected]
