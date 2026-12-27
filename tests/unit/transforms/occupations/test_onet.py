import polars as pl
import pytest

from src.transforms.occupations.onet import (
    archive_scores,
    occ2000_links,
    weighted_feature_mean,
)


def _links(rows: list[tuple[int, int, float]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=["code", "target", "weight"], orient="row")


def test_one_scale_with_detailed_codes_averaged_equally():
    raw = pl.DataFrame(
        {
            "O*NET-SOC Code": ["11-1011.00", "11-1011.03", "11-1011.00", "11-1021.00"],
            "Element ID": ["1.A.1"] * 4,
            "Scale ID": ["IM", "IM", "LV", "IM"],
            "Data Value": [2.0, 4.0, 7.0, 5.0],
        }
    )

    scores = archive_scores(raw, "IM").sort("code")

    assert scores.rows() == [(111011, "1.A.1", 3.0), (111021, "1.A.1", 5.0)]


def test_each_mean_runs_over_the_units_that_have_the_feature():
    # Unit 3 has no "b".
    values = pl.DataFrame(
        {
            "code": [1, 2, 3, 1, 2],
            "element": ["a", "a", "a", "b", "b"],
            "value": [1.0, 2.0, 5.0, 2.0, 4.0],
        }
    )
    links = _links([(1, 10, 1.0), (2, 10, 1.0), (3, 10, 2.0), (3, 20, 1.0)])

    means = weighted_feature_mean(values, links).sort("code", "element")

    # a: (1 + 2 + 2 * 5) / 4; b: (2 + 4) / 2.
    assert means.rows() == [(10, "a", 3.25), (10, "b", 3.0), (20, "a", 5.0)]


def test_units_of_zero_weight_leave_the_feature_missing():
    values = pl.DataFrame({"code": [1], "element": ["a"], "value": [1.0]})

    assert weighted_feature_mean(values, _links([(1, 10, 0.0)])).is_empty()


def test_the_cleaned_dorn_table_gives_the_target():
    weights = pl.DataFrame({"occ2000": [30, 500, 984], "lswt": [1.0, 2.0, 3.0]})
    dorn = pl.DataFrame(
        {"code": [30, 500, 984], "occ1990dd": [227, 303, None]},
        schema={"code": pl.Int64, "occ1990dd": pl.Int64},
    )

    links = occ2000_links(weights, dorn)

    assert links.rows() == [(30, 227, 1.0), (500, 303, 2.0)]


def test_a_repeated_occ2000_is_refused():
    weights = pl.DataFrame({"occ2000": [500, 500], "lswt": [1.0, 2.0]})
    dorn = pl.DataFrame({"code": [500], "occ1990dd": [303]})

    with pytest.raises(ValueError, match=r"\[500\]"):
        occ2000_links(weights, dorn)
