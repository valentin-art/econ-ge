import numpy as np
import polars as pl
import pytest

from src.transforms.occupations.distance import feature_distance, wide_features

# Means are 0, so z is proportional to the raw values: 1 and 2 are identical, 3 and 4
# are their opposite, 5 is orthogonal to 1, 6 to 3.
FEATURES = pl.DataFrame(
    {
        "occ1990dd": [1, 2, 3, 4, 5, 6],
        "a": [1.0, 1.0, -1.0, -1.0, 1.0, -1.0],
        "b": [1.0, 1.0, -1.0, -1.0, -1.0, 1.0],
    },
    schema_overrides={"occ1990dd": pl.Int16},
)


def _by_pair(distance: pl.DataFrame) -> dict[tuple[int, int], float | None]:
    return {(a, b): value for a, b, value in distance.rows()}


def test_distance_of_all_ordered_pairs():
    distance = feature_distance(FEATURES, "task_distance")

    assert distance.schema == pl.Schema(
        {
            "occ1990dd_from": pl.Int16,
            "occ1990dd_to": pl.Int16,
            "task_distance": pl.Float64,
        }
    )
    assert distance.height == 36
    pairs = _by_pair(distance)
    assert pairs[1, 2] == pytest.approx(0.0)
    assert pairs[1, 3] == pytest.approx(1.0)
    assert pairs[1, 5] == pytest.approx(0.5)
    assert [pairs[code, code] for code in range(1, 7)] == [0.0] * 6
    assert all(pairs[a, b] == pytest.approx(pairs[b, a]) for a, b in pairs)
    assert all(value is not None and 0 <= value <= 1 for value in pairs.values())


def test_rounding_does_not_leave_the_unit_interval():
    # Every vector occurs twice: many cosines are 1 up to rounding.
    scores = np.tile(np.random.default_rng(0).normal(size=(50, 7)), (2, 1))
    features = pl.DataFrame(scores, orient="row").with_columns(
        occ1990dd=pl.int_range(100, dtype=pl.Int16)
    )

    assert feature_distance(features, "d")["d"].is_between(0, 1).all()


def test_features_are_standardized_without_weights():
    features = pl.DataFrame(
        {"occ1990dd": [1, 2, 3], "a": [0.0, 0.0, 3.0], "b": [3.0, 0.0, 0.0]}
    )

    pairs = _by_pair(feature_distance(features, "d"))

    # Both have mean 1 and the same sd: z is (-1, 2), (-1, -1), (2, -1) up to scale.
    # cos(1, 2) = -1 / sqrt(5 * 2); cos(1, 3) = -4 / 5.
    assert pairs[1, 2] == pytest.approx((1 + 1 / 10**0.5) / 2)
    assert pairs[1, 3] == pytest.approx(0.9)


def test_rescaling_a_feature_changes_nothing():
    rescaled = FEATURES.with_columns(pl.col("a") * 100 + 7)

    assert feature_distance(rescaled, "d")["d"].to_list() == pytest.approx(
        feature_distance(FEATURES, "d")["d"].to_list()
    )


def test_an_incomplete_code_is_null_and_outside_the_mean_and_sd():
    incomplete = pl.DataFrame(
        {"occ1990dd": [7], "a": [100.0], "b": [None]},
        schema=FEATURES.schema,
    )

    pairs = _by_pair(feature_distance(pl.concat([FEATURES, incomplete]), "d"))

    assert len(pairs) == 49
    assert all(pairs[7, code] is None for code in range(1, 8))
    assert all(pairs[code, 7] is None for code in range(1, 8))
    complete = _by_pair(feature_distance(FEATURES, "d"))
    assert {pair: pairs[pair] for pair in complete} == pytest.approx(complete)


def test_a_constant_feature_is_refused():
    with pytest.raises(ValueError, match="constant features: \\['c'\\]"):
        feature_distance(FEATURES.with_columns(c=pl.lit(2.0)), "d")


def test_wide_features_has_a_row_for_every_code():
    values = pl.DataFrame(
        {"code": [8, 4, 4], "element": ["a", "a", "b"], "value": [1.0, 2.0, 3.0]}
    )

    features = wide_features(values, [8, 7, 4])

    assert features.schema["occ1990dd"] == pl.Int16
    assert features.select("occ1990dd", "a", "b").rows() == [
        (4, 2.0, 3.0),
        (7, None, None),
        (8, 1.0, None),
    ]
