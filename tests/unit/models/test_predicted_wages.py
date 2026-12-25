import math

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from src.models.predicted_wages import predict_wages

AA = [[1], [2], [3], [4], [5]]
AKK = [[1], [2], [3], [4, 5]]
RACE_SHIFT = {1: 0.0, 2: -0.2, 3: -0.1}
KEYS = ["income_year", "sex", "educ_group", "pexp_bin"]


def _profile(code: int, pexp: float) -> float:
    """A known quartic per education code."""
    return code + 0.01 * code * pexp - 0.0002 * code * pexp**2 + 1e-7 * pexp**4


def _cells(race_shift=None, years=(2000,)) -> pl.DataFrame:
    shift = RACE_SHIFT if race_shift is None else race_shift
    return pl.DataFrame(
        [
            {
                "income_year": year,
                "sex": sex,
                "educ_group": code,
                "race3": race,
                "pexp_year": pexp,
                "ln_wage": _profile(code, pexp) + shift[race] + 0.3 * (sex == 2),
                "weight": 1.0,
            }
            for year in years
            for sex in (1, 2)
            for code in (1, 2, 3, 4, 5)
            for race in (1, 2, 3)
            for pexp in range(49)
        ]
    )


def _predict(cells, quartic_groups=AA, max_experience=48) -> pl.DataFrame:
    return predict_wages(
        cells,
        ln_column="ln_wage",
        weight_column="weight",
        quartic_groups=quartic_groups,
        max_experience=max_experience,
    )


def _at(table, sex, code, pexp_bin, column="ln_wage", year=2000):
    return table.filter(income_year=year, sex=sex, educ_group=code, pexp_bin=pexp_bin)[
        column
    ].item()


def test_known_coefficients_return_the_value_at_each_midpoint():
    table = _predict(_cells(years=(2000, 2001)))

    assert table.columns == [*KEYS, "ln_wage", "weight_sum"]
    assert table.height == 2 * 2 * 5 * 5
    for row in table.iter_rows(named=True):
        expected = _profile(row["educ_group"], row["pexp_bin"] + 5)
        expected += 0.3 * (row["sex"] == 2)
        assert row["ln_wage"] == pytest.approx(expected, abs=1e-9)
    # 1 + 0.05 - 0.005 + 1e-7 * 625
    assert _at(table, 1, 1, 0) == pytest.approx(1.0450625, abs=1e-9)
    # 2 + 0.9 - 0.81 + 1e-7 * 45**4, plus 0.3 for women
    assert _at(table, 2, 2, 40) == pytest.approx(2.8000625, abs=1e-9)


@pytest.mark.parametrize(("limit", "bins"), [(39, 4), (48, 5)])
def test_bins_follow_the_experience_limit(limit, bins):
    table = _predict(_cells(), max_experience=limit)

    assert table["pexp_bin"].unique().sort().to_list() == [0, 10, 20, 30, 40][:bins]


def test_cells_above_39_do_not_move_the_result_at_39():
    cells = _cells()
    moved = cells.with_columns(
        ln_wage=pl.when(pl.col("pexp_year") >= 40)
        .then(pl.col("ln_wage") + 1)
        .otherwise("ln_wage")
    )

    assert_frame_equal(
        _predict(moved, max_experience=39), _predict(cells, max_experience=39)
    )
    assert _at(_predict(moved), 1, 1, 40) > _at(_predict(cells), 1, 1, 40) + 0.5


def test_race_differences_do_not_move_the_prediction():
    assert_frame_equal(
        _predict(_cells({1: 0.0, 2: -0.7, 3: 0.4})),
        _predict(_cells({1: 0.0, 2: 0.0, 3: 0.0})),
        abs_tol=1e-9,
        rel_tol=0,
    )


def test_race_absent_from_one_year_and_sex_gets_no_dummy():
    cells = _cells().filter(~((pl.col("sex") == 2) & (pl.col("race3") == 2)))

    table = _predict(cells)

    # women: 1.0450625 + 0.3
    assert _at(table, 2, 1, 0) == pytest.approx(1.3450625, abs=1e-9)


def test_weight_sum_is_the_bin_total_over_races():
    cells = _cells().filter(
        ~((pl.col("educ_group") == 1) & pl.col("pexp_year").is_between(30, 39))
    )
    # One cell without a wage: its weight is null too.
    null_cell = (
        (pl.col("sex") == 1)
        & (pl.col("educ_group") == 2)
        & (pl.col("race3") == 1)
        & (pl.col("pexp_year") == 3)
    )
    cells = cells.with_columns(
        ln_wage=pl.when(~null_cell).then("ln_wage"),
        weight=pl.when(~null_cell).then("weight"),
    )

    table = _predict(cells)

    # 3 races x 10 years; x 9 years in the bin 40-48
    assert _at(table, 1, 1, 0, "weight_sum") == 30
    assert _at(table, 1, 1, 40, "weight_sum") == 27
    assert _at(table, 1, 2, 0, "weight_sum") == 29
    assert _at(table, 1, 1, 30, "weight_sum") == 0
    assert _at(table, 1, 2, 0) == pytest.approx(_profile(2, 5), abs=1e-9)


def test_persons_and_aggregated_cells_give_equal_predictions():
    persons = pl.DataFrame(
        [
            {
                "income_year": 2000,
                "sex": sex,
                "educ_group": code,
                "race3": race,
                "pexp_year": pexp,
                "ln_wage": _profile(code, pexp) + math.sin(code * pexp + race + i),
                "weight": 1.0 + (pexp + race + i) % 4,
            }
            for sex in (1, 2)
            for code in (1, 2, 3, 4, 5)
            for race in (1, 2, 3)
            for pexp in range(49)
            for i in range(1 + pexp % 3)
        ]
    )
    cells = persons.group_by(
        "income_year", "sex", "educ_group", "race3", "pexp_year"
    ).agg(
        ln_wage=(pl.col("weight") * pl.col("ln_wage")).sum() / pl.col("weight").sum(),
        weight=pl.col("weight").sum(),
    )

    assert_frame_equal(_predict(cells), _predict(persons), abs_tol=1e-9, rel_tol=0)


def test_shared_quartic_of_akk_differs_when_groups_4_and_5_differ():
    cells = _cells()

    aa = _predict(cells, AA)
    akk = _predict(cells, AKK)

    assert _at(aa, 1, 5, 0) == pytest.approx(_profile(5, 5), abs=1e-9)
    assert abs(_at(akk, 1, 5, 0) - _profile(5, 5)) > 0.01
    assert abs(_at(akk, 1, 4, 0) - _profile(4, 5)) > 0.01
    assert _at(akk, 1, 3, 0) == pytest.approx(_profile(3, 5), abs=1e-9)


@pytest.mark.parametrize(
    "quartic_groups",
    [
        [*AA, [6]],  # listed, absent from the data
        [[1], [2], [3], [4, 5], [5]],  # listed twice
        [[1], [2], [3], [4]],  # in the data, not listed
    ],
)
def test_quartic_groups_cover_every_code_exactly_once(quartic_groups):
    with pytest.raises(ValueError, match="exactly once"):
        _predict(_cells(), quartic_groups)


def test_other_experience_limit_raises():
    with pytest.raises(ValueError, match="39 or 48"):
        _predict(_cells(), max_experience=45)


@pytest.mark.parametrize(
    "gap",
    [
        pl.col("educ_group") == 3,  # no cell of a code
        pl.col("race3") > 0,  # no cell at all has a wage
    ],
)
def test_rank_deficient_regression_names_the_year_and_sex(gap):
    hole = (pl.col("income_year") == 2001) & (pl.col("sex") == 2) & gap
    cells = _cells(years=(2000, 2001)).with_columns(
        ln_wage=pl.when(~hole).then("ln_wage")
    )

    with pytest.raises(ValueError, match="2001, sex 2"):
        _predict(cells)
