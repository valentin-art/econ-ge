"""Successor rule of D-127."""

import polars as pl
import pytest

from src.transforms.occupations.successors import (
    fill_missing,
    fill_vectors,
    successor_cells,
    successor_links,
    successors,
)


def _silver(*rows: tuple) -> pl.LazyFrame:
    """Rows of weight, WKSWORK2, OCC10LY, occ1990dd_ly."""
    return pl.LazyFrame(
        rows,
        schema={
            "weight": pl.Float64,
            "WKSWORK2": pl.Int64,
            "OCC10LY": pl.Int64,
            "occ1990dd_ly": pl.Int16,
        },
        orient="row",
    )


def _cells(*rows: tuple) -> pl.DataFrame:
    """Rows of code, occ2010, weight."""
    return pl.DataFrame(rows, schema=["code", "occ2010", "weight"], orient="row")


def _features(*rows: tuple) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=["code", "element", "value"], orient="row")


def test_cells_count_the_workers_of_last_year_with_an_occ10ly():
    silver = _silver(
        (2.0, 1, 100, 7),
        (3.0, 6, 100, 7),
        (50.0, 0, 200, 7),  # did not work
        (50.0, 9, 200, 7),  # weeks missing
        (50.0, None, 200, 7),
        (50.0, 6, 0, 7),  # NIU
        (50.0, 6, 9999, 7),  # NIU
        (50.0, 6, None, 7),
        (50.0, 6, 200, None),
    )

    out = successor_cells(silver).collect()

    assert out.rows() == [(7, 100, 5.0)]


def test_successor_is_the_occ10ly_of_most_weight_over_all_years():
    # 200 has the most rows of one cell, 100 the most weight: 3 + 3 against 4.
    out = successors(_cells((7, 100, 3.0), (7, 200, 4.0), (7, 100, 3.0)))

    assert out.rows() == [(7, 100, pytest.approx(0.6))]


@pytest.mark.parametrize(
    "rows", [[(7, 300, 2.0), (7, 200, 2.0)], [(7, 200, 2.0), (7, 300, 2.0)]]
)
def test_a_tie_goes_to_the_smaller_code(rows):
    assert successors(_cells(*rows)).rows() == [(7, 200, 0.5)]


@pytest.mark.parametrize(("share", "linked"), [(0.5, True), (0.4999, False)])
def test_the_share_must_reach_the_minimum(share, linked):
    chosen = pl.DataFrame({"code": [7], "successor": [100], "share": [share]})
    pairs = pl.DataFrame({"occ2010": [100], "occ2018": [11]})
    employment = pl.DataFrame({"code": [11], "weight": [2.0]})

    links = successor_links(chosen, pairs, employment, 0.5)

    assert links.rows() == ([(11, 7, 2.0)] if linked else [])


def test_links_of_a_split_code_carry_the_employment_of_each_part():
    chosen = pl.DataFrame({"code": [7], "successor": [100], "share": [1.0]})
    pairs = pl.DataFrame({"occ2010": [100, 100, 100, 200], "occ2018": [11, 12, 13, 14]})
    # 13 has no employment in 2020-25, 14 is a part of another 2010 code.
    employment = pl.DataFrame({"code": [11, 12, 14], "weight": [1.0, 3.0, 9.0]})

    links = successor_links(chosen, pairs, employment, 0.5)

    assert sorted(links.rows()) == [(11, 7, 1.0), (12, 7, 3.0)]


def test_only_the_missing_elements_are_borrowed():
    own = _features((7, "a", 1.0), (8, "a", 2.0), (8, "b", 3.0))
    borrowed = _features((7, "a", 9.0), (7, "b", 4.0), (9, "a", 5.0))

    out = fill_missing(own, borrowed)

    assert sorted(out.rows()) == [
        (7, "a", 1.0, False),
        (7, "b", 4.0, True),
        (8, "a", 2.0, False),
        (8, "b", 3.0, False),
        (9, "a", 5.0, True),
    ]


def test_a_partly_scored_code_takes_the_whole_vector():
    own = _features((1, "a", 1.0), (1, "b", 2.0), (2, "a", 3.0))
    borrowed = _features(
        (1, "a", 9.0), (1, "b", 9.0), (2, "a", 4.0), (2, "b", 5.0), (3, "a", 6.0)
    )

    filled = fill_vectors(own, borrowed, 2)

    # Code 1 keeps its own, code 3 has half a successor vector and stays out.
    assert sorted(filled.rows()) == [
        (1, "a", 1.0, False),
        (1, "b", 2.0, False),
        (2, "a", 4.0, True),
        (2, "b", 5.0, True),
    ]
