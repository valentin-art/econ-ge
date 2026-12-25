"""Relative supply in efficiency units (D-84)."""

import math

import polars as pl
import pytest

from src.models.relative_supply import relative_supply

SHARES = {2: 0.0, 4: 1.0}


def frame(rows):
    """Rows are (income_year, sex, educ_group, pexp_year, wage), hours 10."""
    return pl.DataFrame(
        rows,
        schema={
            "income_year": pl.Int64,
            "sex": pl.Int64,
            "educ_group": pl.Int64,
            "pexp_year": pl.Int64,
            "wage": pl.Float64,
        },
        orient="row",
    ).with_columns(hours_total=pl.lit(10.0))


# Relative wages of the college cell: 200/100 = 2 and 300/200 = 1.5.
TWO_YEARS = [
    (2000, 1, 2, 10, 100.0),
    (2000, 1, 4, 10, 200.0),
    (2001, 1, 2, 10, 200.0),
    (2001, 1, 4, 10, 300.0),
]


def supply(rows, efficiency="average", **settings):
    settings = {"college_share": SHARES, "max_experience": 39, **settings}
    return relative_supply(
        frame(rows), wage_column="wage", efficiency=efficiency, **settings
    )


def ln_supply(rows, *args, **settings):
    return supply(rows, *args, **settings)["ln_supply"].to_list()


def test_average_takes_the_mean_of_relative_wages():
    result = supply(TWO_YEARS[::-1])

    assert result.columns == ["income_year", "ln_supply", "hours_share_no_wage"]
    assert result["income_year"].to_list() == [2000, 2001]
    # (2 + 1.5) / 2; a ratio of average wages would be 250 / 150 = 5/3.
    assert result["ln_supply"].to_list() == pytest.approx([math.log(1.75)] * 2)
    assert result["hours_share_no_wage"].to_list() == [0.0, 0.0]


def test_annual_takes_the_relative_wage_of_the_year():
    expected = [math.log(2), math.log(1.5)]

    assert ln_supply(TWO_YEARS, "annual") == pytest.approx(expected)
    # `annual` ignores `wage_years`, even one the data does not cover.
    assert ln_supply(TWO_YEARS, "annual", wage_years=[1990, 1990]) == pytest.approx(
        expected
    )


@pytest.mark.parametrize("efficiency", ["average", "annual"])
def test_some_college_counts_half_to_each_side(efficiency):
    rows = [(2000, 1, code, 10, float(code)) for code in range(1, 6)]
    shares = {1: 0, 2: 0, 3: 0.5, 4: 1, 5: 1}

    # Units .5 1 1.5 2 2.5: (.75 + 2 + 2.5) / (.5 + 1 + .75) = 7/3.
    assert ln_supply(rows, efficiency, college_share=shares) == pytest.approx(
        [math.log(7 / 3)]
    )


@pytest.mark.parametrize("efficiency", ["average", "annual"])
def test_a_price_level_of_one_year_changes_nothing(efficiency):
    scaled = [(*row[:4], row[4] * 3) if row[0] == 2001 else row for row in TWO_YEARS]

    assert ln_supply(scaled, efficiency) == pytest.approx(
        ln_supply(TWO_YEARS, efficiency)
    )


def test_the_base_is_men_and_every_sex_has_its_own_unit():
    rows = [
        (2000, 1, 2, 10, 100.0),
        (2000, 2, 2, 10, 50.0),
        (2000, 1, 4, 10, 200.0),
        (2000, 2, 4, 10, 150.0),
    ]

    # Units 1 and .5 for high school, 2 and 1.5 for college: 3.5 / 1.5.
    assert ln_supply(rows) == pytest.approx([math.log(7 / 3)])


def test_wage_years_limits_the_average_but_not_the_output():
    # A cell seen only outside `wage_years` has no unit: 10 of 30 hours.
    result = supply([*TWO_YEARS, (2001, 2, 4, 10, 500.0)], wage_years=[2000, 2000])

    assert result["ln_supply"].to_list() == pytest.approx([math.log(2)] * 2)
    assert result["hours_share_no_wage"].to_list() == pytest.approx([0, 1 / 3])


def test_wage_years_include_both_ends():
    rows = [*TWO_YEARS, (2002, 1, 2, 10, 100.0), (2002, 1, 4, 10, 900.0)]

    assert ln_supply(rows, wage_years=[2000, 2001]) == pytest.approx(
        [math.log(1.75)] * 3
    )


def test_experience_of_40_and_more_counts_only_at_48():
    # Unit of the old college cell is 4; 49 years are outside both.
    rows = [
        (2000, 1, 2, 10, 100.0),
        (2000, 1, 4, 10, 200.0),
        (2000, 1, 4, 40, 400.0),
        (2000, 1, 4, 49, 800.0),
    ]

    assert ln_supply(rows) == pytest.approx([math.log(2)])
    assert ln_supply(rows, max_experience=48) == pytest.approx([math.log(6)])


def test_a_cell_without_a_wage():
    rows = [*TWO_YEARS[:3], (2001, 1, 4, 10, None), (2001, 2, 4, 10, None)]

    # `average` carries the 2000 unit over; the never priced cell stays out.
    average = supply(rows)
    assert average["ln_supply"].to_list() == pytest.approx([math.log(2)] * 2)
    assert average["hours_share_no_wage"].to_list() == pytest.approx([0, 1 / 3])

    annual = supply(
        [*rows, (2001, 1, 4, 11, 400.0)], "annual", college_share={2: 0, 4: 1}
    )
    # 2001: only the pexp 11 college cell is priced, unit 2; 20 of 40 hours are not.
    assert annual["ln_supply"].to_list() == pytest.approx([math.log(2)] * 2)
    assert annual["hours_share_no_wage"].to_list() == pytest.approx([0, 0.5])


@pytest.mark.parametrize("base", [[], [(2001, 1, 2, 10, None)]])
@pytest.mark.parametrize("efficiency", ["average", "annual"])
def test_a_used_year_without_the_base_wage_raises(efficiency, base):
    rows = [*TWO_YEARS[:2], *base, TWO_YEARS[3]]

    with pytest.raises(ValueError, match=r"base wage.*\[2001\]"):
        supply(rows, efficiency)


def test_a_year_average_does_not_use_needs_no_base_wage():
    rows = [*TWO_YEARS[:2], (2001, 1, 2, 10, None), TWO_YEARS[3]]

    assert ln_supply(rows, wage_years=[2000, 2000]) == pytest.approx([math.log(2)] * 2)


@pytest.mark.parametrize("wage_years", [[1999, 2000], [2001, 2000]])
def test_wage_years_outside_the_data_or_reversed_raise(wage_years):
    with pytest.raises(ValueError, match="wage_years"):
        supply(TWO_YEARS, wage_years=wage_years)


@pytest.mark.parametrize(
    "settings",
    [
        {"college_share": {2: 0}},
        {"college_share": {2: 0, 4: 1, 5: 1}},
        {"college_share": {2: 0, 4: 1.5}},
        {"college_share": {2: -0.5, 4: 1}},
        {"max_experience": 40},
        {"efficiency": "yearly"},
    ],
)
def test_bad_settings_raise(settings):
    with pytest.raises(ValueError, match=next(iter(settings))):
        supply(TWO_YEARS, **settings)
