"""Top values: hit records (D-109), the Pareto tail (D-108), the hourly cap (D-110)."""

import hashlib
import math
from collections.abc import Mapping, Sequence
from typing import Any

import polars as pl

from src.cleaning.context import CleaningContext
from src.cleaning.steps.function_step import FunctionResult
from src.cleaning.wages import _year_limit

_TAIL_VALUES = ("draw", "mean", "mean_log")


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


def pareto_top_values(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    tails: Sequence[Mapping[str, Any]],
    seed: int,
    value: str = "draw",
    quantile: float = 0.90,
) -> FunctionResult:
    """Delivered topcode hits replaced by values of a yearly Pareto tail (D-108).

    A tail names `topcode_step`, the value `column`, the Boolean `fit_flag` of
    the fit population and the survey years `start_year`..`end_year`. A hit with
    method 'delivered' gets, by `value`, a `draw`, the tail `mean` or
    `mean_log`, and `_prov_{topcode_step}_method` becomes 'pareto'. `fits` holds
    per tail and year alpha, lo, T, n (rows from lo up) and the number replaced.

    Raises:
        ValueError: unknown `value`; `quantile` outside (0, 1); a hit with a
            null key or a null or negative value; lo >= T, alpha <= 1 or no
            weighted positive value to fit on.
    """
    if value not in _TAIL_VALUES:
        raise ValueError(f"pareto_tail: value={value!r} is not one of {_TAIL_VALUES}")
    if not 0 < quantile < 1:
        raise ValueError(f"pareto_tail: quantile={quantile} is not in (0, 1)")
    records: list[dict] = []
    for tail in tails:
        df, found = _replace_tail(df, value=value, quantile=quantile, seed=seed, **tail)
        records += found
    return FunctionResult(df, fits={"tails": records} if records else {})


def _replace_tail(
    df: pl.DataFrame,
    *,
    topcode_step: str,
    column: str,
    fit_flag: str,
    start_year: int,
    end_year: int,
    value: str,
    quantile: float,
    seed: int,
) -> tuple[pl.DataFrame, list[dict]]:
    """One tail of `pareto_top_values`: the new frame and its `fits` records."""
    method = f"_prov_{topcode_step}_method"
    year = pl.col("survey_year")
    hits = df.with_row_index("_row").filter(
        (pl.col(method) == "delivered")
        & (year.is_between(start_year, end_year) | year.is_null())
    )
    bad = hits.filter(
        year.is_null()
        | pl.col("SERIAL").is_null()
        | pl.col("PERNUM").is_null()
        | (pl.col(column) >= 0).not_().fill_null(True)
    ).height
    if bad:
        raise ValueError(
            f"pareto_tail {topcode_step}: {bad} hit(s) with a null key or a null "
            "or negative value"
        )

    new: list[float | None] = [None] * df.height
    records = []
    for (survey_year,), rows in hits.group_by("survey_year", maintain_order=True):
        threshold = rows[f"_prov_{topcode_step}_threshold"][0]
        alpha, lo, n = _fit_alpha(
            df.filter((year == survey_year) & pl.col(fit_flag)),
            topcode_step=topcode_step,
            column=column,
            year=survey_year,
            threshold=threshold,
            quantile=quantile,
        )
        for row, serial, pernum in rows.select("_row", "SERIAL", "PERNUM").iter_rows():
            if value == "mean":
                new[row] = threshold * alpha / (alpha - 1)
            elif value == "mean_log":
                new[row] = threshold * math.exp(1 / alpha)
            else:
                u = _uniform(seed, survey_year, serial, pernum, topcode_step)
                new[row] = threshold * u ** (-1 / alpha)
        records.append(
            {
                "topcode_step": topcode_step,
                "year": survey_year,
                "alpha": alpha,
                "lo": lo,
                "T": threshold,
                "n": n,
                "replaced": rows.height,
            }
        )

    replaced = pl.lit(pl.Series(new, dtype=pl.Float64))
    return (
        df.with_columns(
            pl.coalesce(replaced, pl.col(column)).alias(column),
            pl.when(replaced.is_not_null())
            .then(pl.lit("pareto"))
            .otherwise(pl.col(method))
            .alias(method),
        ),
        records,
    )


def _fit_alpha(
    population: pl.DataFrame,
    *,
    topcode_step: str,
    column: str,
    year: int,
    threshold: float,
    quantile: float,
) -> tuple[float, float, int]:
    """(alpha, lo, n): weighted ML of a Pareto tail with topcode hits censored at T."""
    hit = pl.col(f"_prov_{topcode_step}_hit").fill_null(False)
    # A null weight is left out of the fit, as in the hours regression.
    positive = population.select(
        pl.when(hit).then(pl.lit(threshold)).otherwise(pl.col(column)).alias("x"),
        pl.col("weight").alias("w"),
        hit.alias("censored"),
    ).filter((pl.col("x") > 0) & pl.col("w").is_not_null())
    where = f"pareto_tail {topcode_step}, survey year {year}"
    if not positive["w"].sum() > 0:
        raise ValueError(f"{where}: no weighted positive value to fit on")
    lo = positive.sort("x").filter(
        pl.col("w").cum_sum() >= quantile * pl.col("w").sum()
    )["x"][0]
    if lo >= threshold:
        raise ValueError(f"{where}: lo={lo} is not below T={threshold}")
    upper = positive.filter(pl.col("x") >= lo)
    exact = upper.filter(~pl.col("censored"))
    censored_weight = float(upper.filter(pl.col("censored"))["w"].sum())
    log_sum = (exact["w"] * (exact["x"] / lo).log()).sum()
    log_sum += math.log(threshold / lo) * censored_weight
    alpha = exact["w"].sum() / log_sum if log_sum > 0 else math.nan
    # At alpha <= 1 the tail has no mean; NaN (nothing above lo) fails too.
    if not alpha > 1:
        raise ValueError(f"{where}: alpha={alpha} is not above 1")
    return alpha, lo, upper.height


def _uniform(
    seed: int, year: int, serial: int, pernum: int, topcode_step: str
) -> float:
    """U in (0, 1) fixed by the person, so row order and other rows do not move it."""
    key = f"{seed}|{int(year)}|{int(serial)}|{int(pernum)}|{topcode_step}"
    digest = hashlib.blake2b(key.encode(), digest_size=8).digest()
    # 52 bits, centred, so neither 0 nor 1 is reachable in float.
    return ((int.from_bytes(digest, "big") >> 12) + 0.5) / 2**52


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
