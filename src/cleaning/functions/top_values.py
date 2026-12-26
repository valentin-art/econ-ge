"""Top values: the records behind a topcode hit (D-109) and the hourly cap (D-110)."""

import polars as pl

from src.cleaning.context import CleaningContext
from src.cleaning.wages import _year_limit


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


def hourly_wage_cap(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    multiplier: float,
    last_year: int,
    topcode_key_groups: list[list[str]],
    deflator_column: str,
    cap: str = "none",
) -> pl.DataFrame:
    """The hourly wage cap, off unless `cap` is "topcode" (D-110).

    Through survey year `last_year`, wage_nom_hr above T x `multiplier` / 1400
    becomes that limit and wage_real_hr is recomputed (D-62); T is the sum of the
    thresholds of the key groups covering the year. `_prov_hourly_cap` is True
    where capped, null where wage_nom_hr is null.

    Raises:
        ValueError: unknown `cap`; no threshold covers a year to be capped, or a
            group covers it only partly.
    """
    if cap not in ("none", "topcode"):
        raise ValueError(f"hourly_wage_cap: cap={cap!r} is not 'none' or 'topcode'")
    limits: dict[int, float] = {}
    if cap == "topcode":
        for year in df["survey_year"].drop_nulls().unique().to_list():
            if year > last_year:
                continue
            found = _year_limit(context, topcode_key_groups, year)
            if found is None:
                raise ValueError(f"hourly_wage_cap: no threshold for {year}")
            # The topcode's own multiplier is not used: the cap has its own.
            limits[year] = found[0] * multiplier / 1400
    limit = pl.col("survey_year").replace_strict(
        limits, default=None, return_dtype=pl.Float64
    )
    hourly = pl.col("wage_nom_hr")
    df = df.with_columns(
        pl.when(hourly.is_not_null())
        .then((hourly > limit).fill_null(False))
        .alias("_prov_hourly_cap")
    )
    nominal = pl.when(pl.col("_prov_hourly_cap")).then(limit).otherwise(hourly)
    return df.with_columns(
        nominal.alias("wage_nom_hr"),
        (nominal * pl.col(deflator_column)).alias("wage_real_hr"),
    )
