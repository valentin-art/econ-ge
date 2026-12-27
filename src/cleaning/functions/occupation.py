"""Occupation columns that are not a crosswalk lookup."""

import polars as pl

from src.cleaning.context import CleaningContext


def occupation_classification(
    df: pl.DataFrame, context: CleaningContext, bands: list[dict]
) -> pl.DataFrame:
    """Adds `occ_class`, the classification of `OCC` and `OCCLY` (D-116).

    `bands` are `{classification, start_year, end_year}` with inclusive survey
    `YEAR`s; a year in no band is null.
    """
    return df.with_columns(
        pl.coalesce(
            pl.when(
                pl.col("YEAR").is_between(band["start_year"], band["end_year"])
            ).then(pl.lit(band["classification"], dtype=pl.String))
            for band in bands
        ).alias("occ_class")
    )
