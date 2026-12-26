"""Records about top values: the threshold and method behind a topcode hit (D-109)."""

import polars as pl

from src.cleaning.context import CleaningContext


def mark_topcode(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    topcode_key: str,
    topcode_step: str,
) -> pl.DataFrame:
    """Threshold and method next to the hit flag of adjuster `topcode_step`.

    `_prov_{topcode_step}_threshold` (Float64) is the `topcode_key` threshold of
    the survey `YEAR`, null where `_prov_{topcode_step}_hit` is null.
    `_prov_{topcode_step}_method` (String) is 'delivered' for a hit (the value
    stays as in the file), else null.
    """
    hit = pl.col(f"_prov_{topcode_step}_hit")
    threshold = pl.lit(None, dtype=pl.Float64)
    for band in context.topcode[topcode_key].thresholds:
        threshold = (
            pl.when(pl.col("YEAR").is_between(band.start_year, band.end_year))
            .then(pl.lit(band.threshold))
            .otherwise(threshold)
        )
    return df.with_columns(
        pl.when(hit.is_not_null())
        .then(threshold)
        .alias(f"_prov_{topcode_step}_threshold"),
        pl.when(hit).then(pl.lit("delivered")).alias(f"_prov_{topcode_step}_method"),
    )
