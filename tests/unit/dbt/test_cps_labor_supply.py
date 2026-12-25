"""cps_labor_supply and the mart coverage test against D-69 and D-49."""

from math import log

import duckdb
import pytest
from conftest import render_model

SAMPLE = "int_cps_wage_sample"
SUPPLY = "cps_labor_supply"
CELLS = "cps_wage_cells"
MARTS = ("cps_wages_weekly", "cps_wages_hourly", SUPPLY, CELLS)

SHARED_SETTINGS = (
    "cps_full_time_flag",
    "cps_worker_class",
    "cps_allocated",
    "cps_weights",
    "cps_experience_rounding",
)
MART_SETTINGS = {
    "cps_wages_weekly": ("cps_weekly_sample", *SHARED_SETTINGS),
    "cps_wages_hourly": ("cps_hourly_sample", *SHARED_SETTINGS),
    SUPPLY: (
        "cps_weekly_sample",
        "cps_hourly_sample",
        "cps_labor_sample",
        *SHARED_SETTINGS,
    ),
    CELLS: ("cps_weekly_sample", "cps_hourly_sample", *SHARED_SETTINGS),
}
BOGUS_BUILDS = [
    (mart, {setting: "bogus"})
    for mart, settings in MART_SETTINGS.items()
    for setting in settings
] + [
    # no FTFY branch is taken
    (
        mart,
        {
            "cps_weekly_sample": "all_workers",
            "cps_hourly_sample": "all_workers",
            "cps_full_time_flag": "bogus",
        },
    )
    for mart in MARTS
]

SELF_EMPLOYED = {"wage_worker": False, "self_employed": True, "classwly": 13}
UNPAID_FAMILY = {"wage_worker": False, "classwly": 29}


@pytest.fixture
def cells(build_models):
    """The mart's rows as dicts, in cell order."""

    def read(rows, **overrides):
        con = build_models(rows, SAMPLE, SUPPLY, **overrides)
        result = con.execute(f"select * from {SUPPLY} order by all")
        names = [column[0] for column in result.description]
        return [dict(zip(names, row, strict=True)) for row in result.fetchall()]

    return read


def test_hours_and_prices(cells):
    rows = [
        {
            "wgt_hrs": 2080.0,
            "wage_real_wk": 500.0,
            "wgt_wks": 10.0,
            "wage_real_hr": 10.0,
        },
        {
            "wgt_hrs": 4160.0,
            "wage_real_wk": 1000.0,
            "wgt_wks": 30.0,
            "wage_real_hr": 25.0,
        },
    ]

    (cell,) = cells(rows)

    assert cell == {
        "income_year": 1989,
        "sex": 1,
        "educ_group": 2,
        "educ_scheme": "cps_educ_educ4",
        "pexp_year": 15,
        "hours_total": pytest.approx(6240.0),
        "ftfy_equivalent": pytest.approx(3.0),
        "n_obs_hours": 2,
        "wage_real_wk_mean": pytest.approx(875.0),
        "ln_wage_real_wk_mean": pytest.approx((10 * log(500) + 30 * log(1000)) / 40),
        "n_obs_wk": 2,
        "weight_sum_wk": pytest.approx(40.0),
        # hourly weight is wgt_hrs: (2080 * 10 + 4160 * 25) / 6240
        "wage_real_hr_mean": pytest.approx(20.0),
        "ln_wage_real_hr_mean": pytest.approx((log(10) + 2 * log(25)) / 3),
        "n_obs_hr": 2,
        "weight_sum_hr": pytest.approx(6240.0),
    }


@pytest.mark.parametrize(
    "extra",
    [
        SELF_EMPLOYED,
        {"_prov_wage_allocation_allocated": True},
        {"wage_low_wk_km": True, "wage_low_hr_km": True},
    ],
    ids=["self_employed", "allocated", "low_wage"],
)
def test_row_adds_hours_but_no_wage(cells, extra):
    rows = [
        {"wgt_hrs": 2080.0},
        {"wgt_hrs": 4160.0, "wage_real_wk": 9000.0, "wage_real_hr": 90.0} | extra,
    ]

    (cell,) = cells(rows)

    assert (cell["hours_total"], cell["n_obs_hours"]) == (6240.0, 2)
    assert (cell["wage_real_wk_mean"], cell["n_obs_wk"]) == (500.0, 1)
    assert (cell["wage_real_hr_mean"], cell["n_obs_hr"]) == (12.5, 1)
    assert cell["ln_wage_real_wk_mean"] == pytest.approx(log(500))
    assert cell["ln_wage_real_hr_mean"] == pytest.approx(log(12.5))
    assert (cell["weight_sum_wk"], cell["weight_sum_hr"]) == (5000.0, 2080.0)


def test_each_price_reads_its_own_sample(cells):
    # part-year: in the hourly sample only
    rows = [{}, {"full_year": False, "wage_real_wk": 9000.0, "wage_real_hr": 37.5}]

    (cell,) = cells(rows)

    assert (cell["wage_real_wk_mean"], cell["n_obs_wk"]) == (500.0, 1)
    # (12.5 + 37.5) / 2 at equal wgt_hrs
    assert (cell["wage_real_hr_mean"], cell["n_obs_hr"]) == (25.0, 2)
    assert cell["ln_wage_real_wk_mean"] == pytest.approx(log(500))
    assert cell["ln_wage_real_hr_mean"] == pytest.approx((log(12.5) + log(37.5)) / 2)
    assert (cell["weight_sum_wk"], cell["weight_sum_hr"]) == (5000.0, 400000.0)


def test_person_weight_applies_to_prices(cells):
    rows = [
        {"weight": 10.0, "wgt_hrs": 2080.0, "wage_real_hr": 10.0},
        {
            "weight": 30.0,
            "wgt_hrs": 4160.0,
            "wage_real_wk": 1000.0,
            "wage_real_hr": 25.0,
        },
    ]

    (cell,) = cells(rows, cps_weights="person")

    # (10 * 500 + 30 * 1000) / 40 and (10 * 10 + 30 * 25) / 40
    assert cell["wage_real_wk_mean"] == pytest.approx(875.0)
    assert cell["wage_real_hr_mean"] == pytest.approx(21.25)
    assert cell["ln_wage_real_wk_mean"] == pytest.approx(
        (10 * log(500) + 30 * log(1000)) / 40
    )
    assert cell["ln_wage_real_hr_mean"] == pytest.approx(
        (10 * log(10) + 30 * log(25)) / 40
    )
    assert (cell["weight_sum_wk"], cell["weight_sum_hr"]) == (40.0, 40.0)


@pytest.mark.parametrize(
    ("labor_sample", "hours", "n_obs"),
    [("wage_and_self_employed", 2080.0, 1), ("all_workers", 6240.0, 2)],
)
def test_unpaid_family_hours(cells, labor_sample, hours, n_obs):
    rows = [
        {"wgt_hrs": 2080.0},
        UNPAID_FAMILY | {"wgt_hrs": 4160.0, "wage_real_wk": None, "wage_real_hr": None},
    ]

    (cell,) = cells(rows, cps_labor_sample=labor_sample)

    assert (cell["hours_total"], cell["n_obs_hours"]) == (hours, n_obs)
    assert (cell["n_obs_wk"], cell["n_obs_hr"]) == (1, 1)


@pytest.mark.parametrize(
    ("setting", "hours"),
    [
        ({"cps_worker_class": "private"}, 6240.0),
        ({"cps_age_max": 50}, 2080.0),
        # the wage weight changes, hours do not
        ({"cps_weights": "person"}, 6240.0),
    ],
)
def test_settings_and_hours(cells, setting, hours):
    rows = [
        {"wgt_hrs": 2080.0},
        {"wgt_hrs": 4160.0, "age": 55, "government_worker": True},
    ]

    (cell,) = cells(rows, **setting)

    assert cell["hours_total"] == hours
    assert cell["ftfy_equivalent"] == pytest.approx(hours / 2080)


def test_cell_without_wage_keeps_its_row(cells):
    (cell,) = cells([SELF_EMPLOYED])

    for price in ("wk", "hr"):
        assert cell[f"wage_real_{price}_mean"] is None
        assert cell[f"ln_wage_real_{price}_mean"] is None
        assert cell[f"weight_sum_{price}"] is None
        assert cell[f"n_obs_{price}"] == 0


def test_one_row_per_single_year_of_pexp(cells):
    rows = [{"pexp": 9.0}, {"pexp": 9.7}, {"pexp": 10.0}, {"pexp": 40.0}]
    rows += [{"pexp": 48.9}, {"pexp": 49.0}]

    result = cells(rows, cps_experience_rounding="floor")

    assert [(c["pexp_year"], c["n_obs_hours"]) for c in result] == [
        (9, 2),
        (10, 1),
        (40, 1),
        (48, 1),
    ]


# in the wage samples, but with no hours
def test_cell_without_hours_has_no_row(cells):
    assert cells([{"wgt_hrs": 0.0}]) == []


def test_coverage_returns_the_missing_years(build_models):
    rows = [
        {"income_year": 1989},
        # hours only
        {"income_year": 1990, "_prov_wage_allocation_allocated": True},
        # in no sample
        {"income_year": 1991, "sex": None},
    ]
    con = build_models(rows, SAMPLE, *MARTS)

    result = con.execute(render_model("cps_marts_cover_silver_years"))

    assert sorted(result.fetchall()) == [
        ("cps_labor_supply", 1991),
        ("cps_wage_cells", 1990),
        ("cps_wage_cells", 1991),
        ("cps_wages_hourly", 1990),
        ("cps_wages_hourly", 1991),
        ("cps_wages_weekly", 1990),
        ("cps_wages_weekly", 1991),
    ]


def test_coverage_skips_only_the_known_gaps(build_models):
    rows = [
        {"income_year": 1989},
        # in the wage marts, no labour supply (D-73)
        {"income_year": 1961},
        # in no mart: survey year 1963 has no education
        {"income_year": 1962, "educ_group": None},
        # an unknown gap
        {"income_year": 1964, "educ_group": None},
    ]
    con = build_models(rows, SAMPLE, *MARTS)

    result = con.execute(render_model("cps_marts_cover_silver_years"))

    assert sorted(result.fetchall()) == [
        ("cps_labor_supply", 1964),
        ("cps_wage_cells", 1964),
        ("cps_wages_hourly", 1964),
        ("cps_wages_weekly", 1964),
    ]


def test_coverage_reports_1961_missing_from_a_wage_mart(build_models):
    con = build_models([{"income_year": 1961, "educ_group": None}], SAMPLE, *MARTS)

    result = con.execute(render_model("cps_marts_cover_silver_years"))

    assert sorted(result.fetchall()) == [
        ("cps_wage_cells", 1961),
        ("cps_wages_hourly", 1961),
        ("cps_wages_weekly", 1961),
    ]


@pytest.mark.parametrize("rows", [[], [{}]], ids=["empty", "one_row"])
@pytest.mark.parametrize(("mart", "overrides"), BOGUS_BUILDS)
def test_unknown_setting_fails_the_mart_build(build_models, mart, overrides, rows):
    con = build_models(rows, SAMPLE, **overrides)

    with pytest.raises(duckdb.ConversionException, match="bogus"):
        con.execute(f"create table {mart} as {render_model(mart, **overrides)}")
