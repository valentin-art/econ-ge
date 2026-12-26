"""YAML tables against D-100, D-101 and D-104, run in in-memory DuckDB."""

from math import log

import duckdb
import pytest

from src.gold.tables import parse_gold_file, select_sql

BLOCK = {"weight": "w", "include": ["inc"], "exclude": ["exc"], "mean_log": ["x", "y"]}
ROW = {"year": 1, "inc": True, "exc": False, "w": 1.0, "x": 2.0, "y": 3.0}
TYPES = "year integer, inc boolean, exc boolean, w double, x double, y double"


def _content(**table) -> dict:
    return {
        "silver": "s",
        "tables": {"t": {"source": "src_t", "cells": ["year"], **table}},
    }


def _query(rows: list[dict], blocks: dict, **keys) -> list[dict]:
    table = parse_gold_file(_content(blocks=blocks, **keys), "f.yaml").tables["t"]
    con = duckdb.connect()
    con.execute(f"create table src_t ({TYPES})")
    for row in rows:
        values = list((ROW | row).values())
        con.execute(
            f"insert into src_t values ({', '.join('?' * len(values))})", values
        )
    result = con.execute(select_sql(table, "src_t") + " order by all")
    names = [column[0] for column in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


def test_weighted_means_of_logs():
    rows = [{"w": 1.0, "x": 2.0, "y": 3.0}, {"w": 3.0, "x": 8.0, "y": 27.0}]

    (cell,) = _query(rows, {"a": BLOCK})

    assert cell == {
        "year": 1,
        "ln_x_mean": pytest.approx((log(2) + 3 * log(8)) / 4),
        "ln_y_mean": pytest.approx((log(3) + 3 * log(27)) / 4),
        "n_obs_a": 2,
        "weight_sum_a": pytest.approx(4.0),
    }


@pytest.mark.parametrize(
    ("row", "kept"),
    [
        ({"inc": True}, True),
        ({"inc": False}, False),
        ({"inc": None}, False),
        ({"exc": True}, False),
        ({"exc": False}, True),
        ({"exc": None}, True),
        ({"w": None}, False),
        ({"w": 0.0}, False),
        # one null value takes the row out of every number of the block
        ({"x": None}, False),
        ({"y": None}, False),
    ],
)
def test_rows_of_a_block(row, kept):
    # a second, plain row keeps the cell
    (cell,) = _query([{}, row], {"a": BLOCK})

    assert cell["n_obs_a"] == 1 + kept
    assert cell["weight_sum_a"] == pytest.approx(1.0 + kept)


def test_cell_of_any_block_and_blocks_apart():
    blocks = {
        "a": {"weight": "w", "mean_log": ["x"]},
        "b": {"weight": "w", "mean_log": ["y"]},
    }
    rows = [
        {"year": 1, "y": None},
        {"year": 2, "x": None},
        {"year": 3, "x": None, "y": None},
    ]

    result = _query(rows, blocks)

    assert [(c["year"], c["n_obs_a"], c["n_obs_b"]) for c in result] == [
        (1, 1, 0),
        (2, 0, 1),
    ]
    assert result[0]["ln_y_mean"] is None
    assert result[0]["weight_sum_b"] is None


def test_weighted_means_of_values():
    rows = [{"w": 1.0, "x": 2.0}, {"w": 3.0, "x": 8.0}]

    (cell,) = _query(rows, {"a": {"weight": "w", "mean": ["x"], "mean_log": ["x"]}})

    assert cell == {
        "year": 1,
        "x_mean": pytest.approx((2 + 3 * 8) / 4),
        "ln_x_mean": pytest.approx((log(2) + 3 * log(8)) / 4),
        "n_obs_a": 2,
        "weight_sum_a": pytest.approx(4.0),
    }


def test_null_in_a_mean_column_leaves_the_block():
    rows = [{"w": 1.0, "x": 2.0}, {"w": 5.0, "x": None}]

    (cell,) = _query(rows, {"a": {"weight": "w", "mean": ["x"]}})

    assert cell == {
        "year": 1,
        "x_mean": pytest.approx(2.0),
        "n_obs_a": 1,
        "weight_sum_a": pytest.approx(1.0),
    }


def test_total_names_the_weight_sum():
    rows = [{"w": 1.0}, {"w": 3.0}]

    (cell,) = _query(rows, {"a": {"weight": "w", "total": True}})

    assert cell == {"year": 1, "n_obs_a": 2, "a_total": pytest.approx(4.0)}


def test_rows_from_is_a_condition_on_the_cell():
    blocks = {
        "a": {"weight": "w", "mean": ["x"]},
        "b": {"weight": "w", "mean": ["y"]},
    }
    rows = [
        {"year": 1, "x": 2.0, "y": None},
        {"year": 1, "x": None, "y": 5.0},
        {"year": 2, "x": None, "y": 7.0},
    ]

    (cell,) = _query(rows, blocks, rows_from="a")

    # the second row counts in `b` although it is not in `a`
    assert (cell["year"], cell["n_obs_a"], cell["n_obs_b"]) == (1, 1, 1)
    assert cell["y_mean"] == pytest.approx(5.0)


def test_block_without_flags_or_values():
    (cell,) = _query([{"x": None}, {"w": 0.0}], {"a": {"weight": "w"}})

    assert cell == {"year": 1, "n_obs_a": 1, "weight_sum_a": pytest.approx(1.0)}


def test_null_cell_stays_a_row():
    result = _query([{"year": None}], {"a": BLOCK})

    assert [(c["year"], c["n_obs_a"]) for c in result] == [(None, 1)]


def test_missing_column_fails_by_name():
    # `n_obs_a` is also an output name, which an unqualified weight would resolve to
    with pytest.raises(duckdb.BinderException, match="n_obs_a"):
        _query([], {"a": {"weight": "n_obs_a"}})


@pytest.mark.parametrize(
    ("content", "key"),
    [
        ({"tables": _content(blocks={"a": BLOCK})["tables"]}, "silver"),
        (_content(blocks={"a": BLOCK}) | {"extra": 1}, "extra"),
        ({"silver": "s", "tables": {}}, "tables"),
        (_content(blocks={"a": BLOCK}, source="src t"), "source"),
        (_content(), "blocks"),
        (_content(blocks={}), "blocks"),
        (_content(blocks={"a": BLOCK}, cells=[]), "cells"),
        (_content(blocks={"a": BLOCK}, filter="x > 1"), "filter"),
        (_content(blocks={"a": BLOCK}, rows_from="z"), "rows_from"),
        (_content(blocks={"a": {"include": ["inc"]}}), "weight"),
        (_content(blocks={"a": BLOCK | {"median": ["x"]}}), "median"),
        (_content(blocks={"a": BLOCK | {"weight": "w * 2"}}), "weight"),
        (_content(blocks={"a": BLOCK | {"include": "inc"}}), "include"),
        (_content(blocks={"a b": BLOCK}), "a b"),
        (None, "f.yaml"),
    ],
)
def test_bad_file_names_the_file_and_key(content, key):
    with pytest.raises(ValueError, match=r"f\.yaml") as error:
        parse_gold_file(content, "f.yaml")

    assert key in str(error.value)


def test_source_is_optional():
    content = {
        "silver": "s",
        "tables": {"t": {"cells": ["year"], "blocks": {"a": BLOCK}}},
    }

    assert parse_gold_file(content, "f.yaml").tables["t"].source is None


@pytest.mark.parametrize(
    ("table", "names"),
    [
        ({"blocks": {"a": {"weight": "w"}, "A": {"weight": "w"}}}, "n_obs_A, n_obs_a"),
        ({"cells": ["year", "Year"], "blocks": {"a": {"weight": "w"}}}, "Year, year"),
        ({"cells": ["N_obs_a"], "blocks": {"a": {"weight": "w"}}}, "N_obs_a, n_obs_a"),
    ],
    ids=["blocks", "cells", "cell-and-output"],
)
def test_column_written_twice_in_another_case(table, names):
    with pytest.raises(ValueError, match=f"written twice: {names}"):
        parse_gold_file(_content(**table), "f.yaml")


@pytest.mark.parametrize("value", [0.0, -1.0])
def test_log_is_not_taken_outside_the_block(value):
    rows = [{"x": 2.0}, {"inc": False, "x": value}]

    # block `all` keeps the second row past `where`, so the sum of `a` meets it
    blocks = {
        "a": {"weight": "w", "include": ["inc"], "mean_log": ["x"]},
        "all": {"weight": "w"},
    }
    (cell,) = _query(rows, blocks)

    assert cell["ln_x_mean"] == pytest.approx(log(2))


@pytest.mark.parametrize("value", [0.0, -1.0])
def test_log_of_a_non_positive_value_in_the_block_fails(value):
    with pytest.raises(duckdb.OutOfRangeException, match="logarithm"):
        _query([{"x": value}], {"a": {"weight": "w", "mean_log": ["x"]}})


def test_column_written_twice():
    blocks = {"a": BLOCK, "b": BLOCK}

    with pytest.raises(ValueError, match="ln_x_mean, ln_y_mean"):
        parse_gold_file(_content(blocks=blocks), "f.yaml")
