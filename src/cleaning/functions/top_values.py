"""Top values: hits (D-109), swap (D-107), Pareto tail (D-108), hourly cap (D-110)."""

import hashlib
import math
from collections.abc import Mapping, Sequence
from typing import Any, cast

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


def swap_top_values(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    swap_key: str,
    values: Sequence[Mapping[str, str]],
    start_year: int,
    end_year: int,
    max_unmatched_share: float,
) -> FunctionResult:
    """Delivered topcode hits replaced by the person's Census swap value (D-107).

    A variable of `values` has the swap `source`, `topcode_step` and the value
    `column`. In survey years `start_year`..`end_year` a hit takes the value of
    `context.donors[swap_key]` at HSEQ = h_seq and PERNUM + 40 = pppos if it is at
    or above T, and `_prov_{topcode_step}_method` becomes 'swap'. Other hits stay
    'delivered'. `branches` count per source hits, swapped, equal_t, below_t and
    unmatched (no value, or one below T).

    Raises:
        ValueError: a repeated (survey_year, h_seq, pppos, source) in the swap
            values or (survey_year, HSEQ, PERNUM) among hits; unmatched hits of a
            year above `max_unmatched_share` of its hits, all variables together.
    """
    swap = context.donors[swap_key].frame
    if swap.select("survey_year", "h_seq", "pppos", "source").is_duplicated().any():
        raise ValueError("census_swap: (h_seq, pppos, source) repeats in a swap year")
    years = pl.col("survey_year").is_between(start_year, end_year)
    delivered = [
        pl.col(f"_prov_{v['topcode_step']}_method") == "delivered" for v in values
    ]
    hit_rows = df.filter(years & pl.any_horizontal(delivered))
    if hit_rows.select("survey_year", "HSEQ", "PERNUM").is_duplicated().any():
        raise ValueError("census_swap: (HSEQ, PERNUM) repeats among the hits of a year")

    branches: dict[str, int] = {}
    totals: dict[int, list[int]] = {}  # survey year: [hits, unmatched]
    for variable in values:
        df, counts = _swap_variable(df, swap, variable, years)
        for year, hits, swapped, equal, below in counts.iter_rows():
            found = {
                "hits": hits,
                "swapped": swapped,
                "equal_t": equal,
                "below_t": below,
                "unmatched": hits - swapped,
            }
            for name, n in found.items():
                key = f"{variable['source']}_{name}"
                branches[key] = branches.get(key, 0) + n
            total = totals.setdefault(year, [0, 0])
            total[0] += hits
            total[1] += hits - swapped
    for year, (hits, unmatched) in sorted(totals.items()):
        if hits and unmatched / hits > max_unmatched_share:
            raise ValueError(
                f"census_swap, survey year {year}: {unmatched} of {hits} hits have no "
                f"swap value, above max_unmatched_share={max_unmatched_share}"
            )
    return FunctionResult(df, branches=branches)


def _swap_variable(
    df: pl.DataFrame,
    swap: pl.DataFrame,
    variable: Mapping[str, str],
    years: pl.Expr,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """One variable of `swap_top_values`: the new frame and its counts by year."""
    step, column = variable["topcode_step"], variable["column"]
    method = f"_prov_{step}_method"
    keys = ["_year", "_hseq", "_pppos"]
    found = swap.filter(pl.col("source") == variable["source"]).select(
        pl.col("survey_year").cast(pl.Int64).alias("_year"),
        pl.col("h_seq").cast(pl.Int64).alias("_hseq"),
        pl.col("pppos").cast(pl.Int64).alias("_pppos"),
        pl.col("value").cast(pl.Float64).alias("_swap"),
    )
    joined = df.with_columns(
        pl.col("survey_year").cast(pl.Int64).alias("_year"),
        pl.col("HSEQ").cast(pl.Int64).alias("_hseq"),
        (pl.col("PERNUM").cast(pl.Int64) + 40).alias("_pppos"),
    ).join(found, on=keys, how="left", maintain_order="left")
    threshold = pl.col(f"_prov_{step}_threshold")
    hit = (years & (pl.col(method) == "delivered")).fill_null(False)
    used = hit & (pl.col("_swap") >= threshold).fill_null(False)
    counts = (
        joined.filter(hit)
        .group_by("survey_year")
        .agg(
            hits=pl.len(),
            swapped=used.sum(),
            equal=(used & (pl.col("_swap") == threshold)).sum(),
            below=(pl.col("_swap") < threshold).sum(),
        )
    )
    replaced = joined.with_columns(
        pl.when(used).then(pl.col("_swap")).otherwise(pl.col(column)).alias(column),
        pl.when(used).then(pl.lit("swap")).otherwise(pl.col(method)).alias(method),
    )
    return replaced.drop(*keys, "_swap"), counts


def pareto_top_values(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    tails: Sequence[Mapping[str, Any]],
    seed: int,
    value: str = "draw",
    quantile: float = 0.90,
    wage_srcearn_codes: Sequence[int] = (),
) -> FunctionResult:
    """Delivered topcode hits replaced by values of a yearly Pareto tail (D-108).

    A tail has a unique `name`, `topcode_step`, the value `column` and the survey
    years `start_year`..`end_year`. It is fitted on the rows of its `fit_flag`
    (all rows without one) or takes the alpha of the tail `alpha_from` in the
    same year. `srcearn` ('wage' or 'not_wage') keeps fit and hits to the rows
    with or without a SRCEARN in `wage_srcearn_codes`. A hit with method
    'delivered' gets, by `value`, a `draw`, the tail `mean` or `mean_log`, and
    `_prov_{topcode_step}_method` becomes 'pareto'. `fits` holds per tail and
    year alpha, lo, T, n (rows from lo up; lo and n are null for a borrowed
    alpha) and the number replaced.

    Raises:
        ValueError: unknown `value` or `srcearn`; `quantile` outside (0, 1); a
            repeated `name`; `alpha_from` without a fitted tail for the year; a
            hit with a null key, a null or negative value or no tail of its
            group; lo >= T, alpha <= 1 or no weighted positive value to fit on.
    """
    if value not in _TAIL_VALUES:
        raise ValueError(f"pareto_tail: value={value!r} is not one of {_TAIL_VALUES}")
    if not 0 < quantile < 1:
        raise ValueError(f"pareto_tail: quantile={quantile} is not in (0, 1)")
    named = _named_tails(tails)
    groups = {n: _srcearn_group(t, wage_srcearn_codes) for n, t in named.items()}
    hits = {n: _tail_hits(df, t, groups[n]) for n, t in named.items()}
    # All fits come before any replacement; a lender is fitted without own hits.
    fitted = _fit_tails(df, named, groups, hits, quantile)
    records: list[dict] = []
    for name, tail in named.items():
        df, found = _replace_tail(df, tail, hits[name], fitted, value=value, seed=seed)
        records += found
    for name, tail in named.items():
        left = df.filter(
            (pl.col(f"_prov_{tail['topcode_step']}_method") == "delivered")
            & pl.col("survey_year").is_between(tail["start_year"], tail["end_year"])
        ).height
        if left:
            raise ValueError(f"pareto_tail {name}: {left} hit(s) in no tail's group")
    return FunctionResult(df, fits={"tails": records} if records else {})


def _named_tails(tails: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    named = {tail["name"]: tail for tail in tails}
    if len(named) != len(tails):
        raise ValueError("pareto_tail: two tails have the same name")
    for name, tail in named.items():
        donor = tail.get("alpha_from")
        if donor is not None and (donor not in named or "alpha_from" in named[donor]):
            raise ValueError(
                f"pareto_tail {name}: alpha_from={donor!r} names no fitted tail"
            )
    return named


def _srcearn_group(tail: Mapping[str, Any], codes: Sequence[int]) -> pl.Expr:
    """The rows of the tail; a null SRCEARN is not a wage code, as in the annual wage."""
    group = tail.get("srcearn")
    if group is None:
        return pl.lit(True)
    if group not in ("wage", "not_wage") or not codes:
        raise ValueError(
            f"pareto_tail {tail['name']}: srcearn={group!r} must be 'wage' or "
            "'not_wage', with wage_srcearn_codes"
        )
    is_wage = pl.col("SRCEARN").is_in(list(codes)).fill_null(False)
    return is_wage if group == "wage" else ~is_wage


def _tail_hits(
    df: pl.DataFrame, tail: Mapping[str, Any], group: pl.Expr
) -> pl.DataFrame:
    """The delivered hits of one tail, with their row number in `_row`."""
    year = pl.col("survey_year")
    hits = df.with_row_index("_row").filter(
        (pl.col(f"_prov_{tail['topcode_step']}_method") == "delivered")
        & (year.is_between(tail["start_year"], tail["end_year"]) | year.is_null())
        & group
    )
    bad = hits.filter(
        year.is_null()
        | pl.col("SERIAL").is_null()
        | pl.col("PERNUM").is_null()
        | (pl.col(tail["column"]) >= 0).not_().fill_null(True)
    ).height
    if bad:
        raise ValueError(
            f"pareto_tail {tail['topcode_step']}: {bad} hit(s) with a null key or a "
            "null or negative value"
        )
    return hits


def _fit_tails(
    df: pl.DataFrame,
    named: Mapping[str, Mapping[str, Any]],
    groups: Mapping[str, pl.Expr],
    hits: Mapping[str, pl.DataFrame],
    quantile: float,
) -> dict[tuple[str, int], dict]:
    """alpha, lo, T and n by (fitted tail, year), for the years some hit needs."""
    fitted: dict[tuple[str, int], dict] = {}
    for name, tail in named.items():
        source = tail.get("alpha_from", name)
        donor = named[source]
        for year in hits[name]["survey_year"].unique().sort().to_list():
            if not donor["start_year"] <= year <= donor["end_year"]:
                raise ValueError(
                    f"pareto_tail {name}: alpha_from={source!r} does not cover {year}"
                )
            if (source, year) in fitted:
                continue
            rows = df.filter((pl.col("survey_year") == year) & groups[source])
            if "fit_flag" in donor:
                rows = rows.filter(pl.col(donor["fit_flag"]))
            # Any row with a known hit flag carries the year's threshold.
            column = f"_prov_{donor['topcode_step']}_threshold"
            threshold = cast("float", rows[column].drop_nulls().first())
            alpha, lo, n = _fit_alpha(
                rows,
                name=source,
                topcode_step=donor["topcode_step"],
                column=donor["column"],
                year=year,
                threshold=threshold,
                quantile=quantile,
            )
            fitted[source, year] = {"alpha": alpha, "lo": lo, "T": threshold, "n": n}
    return fitted


def _replace_tail(
    df: pl.DataFrame,
    tail: Mapping[str, Any],
    hits: pl.DataFrame,
    fitted: Mapping[tuple[str, int], dict],
    *,
    value: str,
    seed: int,
) -> tuple[pl.DataFrame, list[dict]]:
    """One tail of `pareto_top_values`: the new frame and its `fits` records."""
    name, step, column = tail["name"], tail["topcode_step"], tail["column"]
    source = tail.get("alpha_from", name)
    new: list[float | None] = [None] * df.height
    records = []
    years = set(hits["survey_year"].to_list())
    years |= {year for fit_name, year in fitted if fit_name == name}
    for survey_year in sorted(years):
        rows = hits.filter(pl.col("survey_year") == survey_year)
        fit = fitted[source, survey_year]
        if source != name:
            threshold = rows[f"_prov_{step}_threshold"][0]
            fit = {"alpha": fit["alpha"], "lo": None, "T": threshold, "n": None}
        alpha, threshold = fit["alpha"], fit["T"]
        for row, serial, pernum in rows.select("_row", "SERIAL", "PERNUM").iter_rows():
            if value == "mean":
                new[row] = threshold * alpha / (alpha - 1)
            elif value == "mean_log":
                new[row] = threshold * math.exp(1 / alpha)
            else:
                u = _uniform(seed, survey_year, serial, pernum, step)
                new[row] = threshold * u ** (-1 / alpha)
        records.append(
            {
                "name": name,
                "topcode_step": step,
                "year": survey_year,
                **fit,
                "replaced": rows.height,
            }
        )

    method = f"_prov_{step}_method"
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
    name: str,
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
    where = f"pareto_tail {name}, survey year {year}"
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
