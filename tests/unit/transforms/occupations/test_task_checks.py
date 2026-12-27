import math

import polars as pl
import pytest

from src.transforms.occupations.task_checks import (
    complete_units,
    correlations,
    rti_onet,
)


def test_rti_onet_by_hand():
    composites = pl.DataFrame(
        {
            "r_cog": [0.25, 1.0, 2.0, None],
            "r_man": [0.75, 1.0, 1.0, None],
            "nr_cog_anal": [1.0, 0.5, 1.5, None],
            "nr_cog_pers": [2.0, 0.5, 0.5, None],
            "nr_man_phys": [2.0, 2.0, 5.0, None],
        }
    )

    # Over the three codes with composites.
    # Routine sums 1, 2, 3: z = (-a, 0, a), a = sqrt(3/2).
    # Cognitive 3, 1, 2: (a, -a, 0). Manual 2, 2, 5: mean 3, sd sqrt(2).
    a, h = math.sqrt(1.5), 1 / math.sqrt(2)
    assert rti_onet(composites)["rti_onet"].to_list() == [
        pytest.approx(-a - a + h),
        pytest.approx(a + h),
        pytest.approx(a - 2 * h),
        None,
    ]


def test_only_codes_with_every_element_are_complete():
    features = pl.DataFrame(
        {"code": [1, 1, 2], "element": ["a", "b", "a"], "value": [1.0, 2.0, 3.0]}
    )

    assert complete_units(features)["code"].to_list() == [1, 1]


def _codes() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "rti": [1.0, 2.0, 3.0, None],
            "rti_onet": [3.0, 2.0, 1.0, 5.0],
            "task_routine": [1.0, 2.0, 3.0, 4.0],
            "r_cog": [1.0, 3.0, 2.0, None],
            "r_man": [2.0, 4.0, 6.0, 8.0],
            "task_abstract": [1.0, 2.0, 3.0, 4.0],
            "nr_cog_anal": [1.0, 2.0, 3.0, 4.0],
            "nr_cog_pers": [4.0, 3.0, 2.0, 1.0],
            "task_manual": [1.0, 2.0, None, 4.0],
            "nr_man_phys": [1.0, None, 3.0, 4.0],
        }
    )


def _pairs() -> pl.DataFrame:
    # Three codes; the diagonal would change `n` and every correlation.
    return pl.DataFrame(
        {
            "occ1990dd_from": [1, 1, 1, 2, 2, 2, 3, 3, 3],
            "occ1990dd_to": [1, 2, 3, 1, 2, 3, 1, 2, 3],
            "task_distance": [0.0, 0.1, 0.2, 0.1, 0.0, 0.3, 0.2, 0.3, 0.0],
            "dot_distance": [0.0, 0.1, 0.3, 0.1, 0.0, 0.2, 0.3, 0.2, 0.0],
            "onet31_distance": [0.0, 0.4, None, 0.4, 0.0, 0.2, None, 0.2, 0.0],
        }
    )


def test_every_check_has_a_row_over_the_rows_with_both_values():
    table = correlations(_codes(), _pairs())

    assert table.schema == pl.Schema(
        {
            "measure": pl.String,
            "left": pl.String,
            "right": pl.String,
            "n": pl.Int64,
            "correlation": pl.Float64,
        }
    )
    assert table["measure"].to_list() == table["left"].to_list()
    assert table.drop("measure").rows() == [
        ("rti", "rti_onet", 3, pytest.approx(-1.0)),
        ("task_routine", "r_cog", 3, pytest.approx(0.5)),
        ("task_routine", "r_man", 4, pytest.approx(1.0)),
        ("task_abstract", "nr_cog_anal", 4, pytest.approx(1.0)),
        ("task_abstract", "nr_cog_pers", 4, pytest.approx(-1.0)),
        ("task_manual", "nr_man_phys", 2, pytest.approx(1.0)),
        ("task_distance", "dot_distance", 3, pytest.approx(0.5)),
        ("task_distance", "onet31_distance", 2, pytest.approx(-1.0)),
    ]
