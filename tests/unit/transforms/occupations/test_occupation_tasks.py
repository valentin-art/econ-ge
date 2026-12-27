import math

import polars as pl
import pytest

from src.transforms.occupations.tasks import (
    check_scores,
    employment_by_code,
    employment_floor,
    routineness,
)


def _scores(rows: list[tuple]) -> pl.DataFrame:
    return pl.DataFrame(
        rows,
        schema=["occ1990dd", "task_abstract", "task_routine", "task_manual"],
        orient="row",
    )


def _employment(weights: dict[int, float]) -> pl.DataFrame:
    return pl.DataFrame(
        {"occ1990dd": list(weights), "weight": list(weights.values())},
        schema={"occ1990dd": pl.Int16, "weight": pl.Float64},
    )


def _checked(rows: list[tuple]) -> pl.DataFrame:
    return check_scores(_scores(rows), {row[0] for row in rows})


@pytest.mark.parametrize(
    ("weights", "expected"),
    [
        # shares 0.05, 1.00: exactly 5% is reached at the first score
        ({1: 5.0, 2: 95.0}, 1.0),
        # shares 0.04, 0.05, 1.00
        ({1: 4.0, 2: 1.0, 3: 95.0}, 2.0),
        # shares 0.04, 0.049, 1.00
        ({1: 4.0, 2: 0.9, 3: 95.1}, 3.0),
    ],
)
def test_floor_is_the_employment_weighted_percentile(weights, expected):
    scores = _checked([(3, 3.0, 1.0, 1.0), (1, 1.0, 1.0, 1.0), (2, 2.0, 1.0, 1.0)])

    floor = employment_floor(scores, _employment(weights), "task_abstract", 0.05)

    assert floor == expected


def test_employment_is_weighted_employed_with_a_code():
    # EMPSTAT 21 is unemployed; the last row has no occ1990dd. Code 4: 2 + 3 = 5.
    silver = pl.LazyFrame(
        {
            "survey_year": [1980] * 4,
            "weight": [2.0, 3.0, 7.0, 11.0],
            "EMPSTAT": [10, 12, 21, 10],
            "WKSWORK2": [6] * 4,
            "OCC": [100] * 4,
            "OCCLY": [100] * 4,
            "occ1990dd": [4, 4, 4, None],
            "occ1990dd_ly": [8] * 4,
            "occ_class": ["1970"] * 4,
            "occ_group": [1] * 4,
            "occ_group_ly": [1] * 4,
        }
    )

    assert employment_by_code(silver).rows() == [(4, 5.0)]


def test_scores_below_the_floor_rise_in_rti_only():
    # Code 3 has no employment and is floored all the same; code 2 is at the floor.
    scores = _checked(
        [(1, 0.0, 0.25, 4.0), (2, 2.0, 0.5, 0.5), (3, 1.0, 8.0, 0.0)],
    )

    tasks = routineness(scores, abstract_floor=2.0, manual_floor=0.5)

    assert tasks.schema == pl.Schema(
        {
            "occ1990dd": pl.Int16,
            "task_abstract": pl.Float64,
            "task_routine": pl.Float64,
            "task_manual": pl.Float64,
            "floored_abstract": pl.Boolean,
            "floored_manual": pl.Boolean,
            "rti": pl.Float64,
        }
    )
    assert tasks.drop("rti").rows() == [
        (1, 0.0, 0.25, 4.0, True, False),
        (2, 2.0, 0.5, 0.5, False, False),
        (3, 1.0, 8.0, 0.0, True, True),
    ]
    # ln R - ln M - ln A: routine 0.25 stays below both floors
    assert tasks["rti"].to_list() == pytest.approx(
        [
            math.log(0.25 / (4.0 * 2.0)),
            math.log(0.5 / (0.5 * 2.0)),
            math.log(8.0 / (0.5 * 2.0)),
        ]
    )


@pytest.mark.parametrize(
    ("routine", "abstract_floor", "manual_floor"),
    [(0.0, 1.0, 1.0), (1.0, 0.0, 1.0), (1.0, 1.0, 0.0)],
)
def test_no_logarithm_of_a_nonpositive_score(routine, abstract_floor, manual_floor):
    scores = _checked([(1, 1.0, routine, 1.0)])

    with pytest.raises(ValueError, match="<= 0"):
        routineness(scores, abstract_floor, manual_floor)


def test_stata_float_codes_match_the_valid_codes():
    scores = _scores([(2.0, 1.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0)])

    assert check_scores(scores, {1, 2})["occ1990dd"].to_list() == [1, 2]


@pytest.mark.parametrize(
    ("rows", "problem"),
    [
        ([(1, 1.0, 1.0, 1.0)], "missing"),
        ([(1, 1.0, 1.0, 1.0), (2, 1.0, 1.0, 1.0), (3, 1.0, 1.0, 1.0)], "extra"),
        ([(1, 1.0, 1.0, 1.0), (2, 1.0, 1.0, 1.0), (2, 1.0, 1.0, 1.0)], "repeated"),
        ([(1, 1.0, 1.0, 1.0), (2, 1.0, None, 1.0)], "null score"),
    ],
)
def test_the_scores_cover_the_valid_codes_once(rows, problem):
    with pytest.raises(ValueError, match=problem):
        check_scores(_scores(rows), {1, 2})
