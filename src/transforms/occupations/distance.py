"""Distances between `occ1990dd` occupations over feature vectors (D-114, D-124)."""

from collections.abc import Collection

import numpy as np
import polars as pl


def wide_features(values: pl.DataFrame, codes: Collection[int]) -> pl.DataFrame:
    """One row per code of `codes`, one column per element, null where missing."""
    wide = values.pivot(on="element", index="code", values="value")
    return (
        pl.DataFrame({"occ1990dd": sorted(codes)}, schema={"occ1990dd": pl.Int16})
        .join(
            wide.with_columns(pl.col("code").cast(pl.Int16)),
            left_on="occ1990dd",
            right_on="code",
            how="left",
        )
        .sort("occ1990dd")
    )


def feature_distance(features: pl.DataFrame, name: str) -> pl.DataFrame:
    """(1 - cosine) / 2 for all ordered pairs of `occ1990dd`.

    Every column but `occ1990dd` is a feature, standardized without weights over the
    codes that have all of them; a pair with any other code is null.

    Raises:
        ValueError: a feature is constant.
    """
    features = features.sort("occ1990dd")
    codes = features["occ1990dd"]
    matrix = features.drop("occ1990dd")
    complete = matrix.select(
        ~pl.any_horizontal(pl.all().is_null() | pl.all().is_nan())
    ).to_series()
    scores = matrix.filter(complete).to_numpy()
    constant = [
        column
        for column, spread in zip(matrix.columns, np.ptp(scores, axis=0), strict=True)
        if spread == 0
    ]
    if constant:
        raise ValueError(f"constant features: {constant}")

    z = (scores - scores.mean(axis=0)) / scores.std(axis=0)
    unit = z / np.linalg.norm(z, axis=1, keepdims=True)
    distance = np.clip((1 - unit @ unit.T) / 2, 0, 1)
    np.fill_diagonal(distance, 0)

    size = len(codes)
    pairs = np.full((size, size), np.nan)
    rows = np.flatnonzero(complete.to_numpy())
    pairs[np.ix_(rows, rows)] = distance
    return pl.DataFrame(
        {
            "occ1990dd_from": np.repeat(codes.to_numpy(), size),
            "occ1990dd_to": np.tile(codes.to_numpy(), size),
            name: pl.Series(pairs.ravel(), nan_to_null=True),
        }
    )
