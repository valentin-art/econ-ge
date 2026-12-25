"""Annual wage from its components (D-59) and their allocation flag (D-66); weekly and
hourly wage rates (D-60, D-61).
"""

import polars as pl
import structlog

from src.cleaning.context import CleaningContext

log = structlog.get_logger(__name__)


def wage_annual_from_components(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    first_year: int,
    wage_srcearn_codes: list[int],
) -> pl.DataFrame:
    """From survey year `first_year`, wage_annual_nom = longest-job earnings
    (only when SRCEARN is a wage code, else 0) + other wages, the sum of
    aa_clean's incer1 + incwg1 (`clean7909km.do:588`). Null if a needed
    component is null (a null SRCEARN counts as not a wage code).

    `_prov_wage_topcode_hit` is True when a needed component hit its topcode,
    null if the wage is null or an unresolved component flag is null.
    `_prov_wage_topcode_missing` is True when a needed component is a missing
    code. Earlier rows are unchanged.
    """
    post = pl.col("survey_year") >= first_year
    is_wage = pl.col("SRCEARN").is_in(wage_srcearn_codes).fill_null(False)
    job = pl.col("earn_longest_job_nom")
    other = pl.col("wage_other_nom")
    job_hit = pl.when(is_wage).then(pl.col("_prov_longest_job_topcode_hit"))
    job_missing = is_wage & pl.col("_prov_longest_job_topcode_missing")
    wage = pl.when(is_wage).then(job).otherwise(0.0) + other
    hit = pl.any_horizontal(
        job_hit.otherwise(False), pl.col("_prov_other_wage_topcode_hit")
    )
    missing = job_missing | pl.col("_prov_other_wage_topcode_missing")
    return df.with_columns(
        pl.when(post)
        .then(wage)
        .otherwise(pl.col("wage_annual_nom"))
        .alias("wage_annual_nom"),
        pl.when(post)
        .then(pl.when(wage.is_null()).then(None).otherwise(hit))
        .otherwise(pl.col("_prov_wage_topcode_hit"))
        .alias("_prov_wage_topcode_hit"),
        pl.when(post)
        .then(missing)
        .otherwise(pl.col("_prov_wage_topcode_missing"))
        .alias("_prov_wage_topcode_missing"),
    )


def wage_allocation_from_components(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    first_year: int,
    wage_srcearn_codes: list[int],
) -> pl.DataFrame:
    """From survey year `first_year`, rewrites `_prov_wage_allocation_allocated`
    (D-66): for a wage-code SRCEARN, the Kleene `|` of the two component flags;
    any other or null SRCEARN gives False. Earlier rows are unchanged.
    """
    is_wage = pl.col("SRCEARN").is_in(wage_srcearn_codes).fill_null(False)
    either = pl.col("_prov_longest_job_allocation_allocated") | pl.col(
        "_prov_other_wage_allocation_allocated"
    )
    return df.with_columns(
        pl.when(pl.col("survey_year") >= first_year)
        .then(pl.when(is_wage).then(either).otherwise(False))
        .otherwise(pl.col("_prov_wage_allocation_allocated"))
        .alias("_prov_wage_allocation_allocated")
    )


def wage_rates(
    df: pl.DataFrame, context: CleaningContext, *, deflator_column: str
) -> pl.DataFrame:
    """Weekly and hourly wages, nominal and real (D-60: real = nominal x
    `deflator_column`, base 2008, no rounding). Any class of worker: gold
    filters on wage_worker (D-61).

    wage_nom_wk = wage_annual_nom / weeks_worked where both are > 0, else null;
    wage_nom_hr = wage_nom_wk / usual_hours where usual_hours > 0, else null.
    A null deflator gives null real wages.
    """
    weekly = (
        pl.when((pl.col("wage_annual_nom") > 0) & (pl.col("weeks_worked") > 0))
        .then(pl.col("wage_annual_nom") / pl.col("weeks_worked"))
        .otherwise(None)
    )
    df = df.with_columns(weekly.alias("wage_nom_wk"))
    hourly = (
        pl.when(pl.col("usual_hours") > 0)
        .then(pl.col("wage_nom_wk") / pl.col("usual_hours"))
        .otherwise(None)
    )
    df = df.with_columns(hourly.alias("wage_nom_hr"))
    deflator = pl.col(deflator_column)
    return df.with_columns(
        (pl.col("wage_nom_wk") * deflator).alias("wage_real_wk"),
        (pl.col("wage_nom_hr") * deflator).alias("wage_real_hr"),
    )


def _year_limit(
    context: CleaningContext, key_groups: list[list[str]], year: int
) -> tuple[float, float] | None:
    """(sum of the thresholds covering `year`, their common multiplier), or None.

    A group covers the year when all its keys do; a partly covered group raises.
    """
    thresholds, multipliers = [], set()
    for group in key_groups:
        covering = []
        for key in group:
            cfg = context.topcode[key]
            for band in cfg.thresholds:
                if band.start_year <= year <= band.end_year:
                    covering.append(key)
                    thresholds.append(band.threshold)
                    multipliers.add(
                        cfg.multiplier if band.multiplier is None else band.multiplier
                    )
        # TopcodeConfig rejects overlapping bands, so a key covers a year once.
        if covering and set(covering) != set(group):
            raise ValueError(
                f"wage_rate_topcode: survey year {year} is covered by {covering} "
                f"but not by all of {group}"
            )
    if not thresholds:
        return None
    if len(multipliers) > 1:
        raise ValueError(
            f"wage_rate_topcode: topcode keys {key_groups} disagree on the "
            f"multiplier in survey year {year}: {sorted(multipliers)}"
        )
    return sum(thresholds), multipliers.pop()


def wage_rate_topcode(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    topcode_key_groups: list[list[str]],
    deflator_column: str,
) -> pl.DataFrame:
    """Rate topcode flags and the hourly cap (D-62; aa_clean §12.2, §12.4,
    `clean7909km.do:578-581`). Per survey year, limit = T x m where T is the sum
    of the thresholds of the key groups covering that year and m their common
    multiplier (the annual topcode's own). A group is a set of keys that are
    summed together, e.g. the two wage components after 1987.

    `_prov_wage_rate_topcode_wk` = wage_nom_wk > limit / 40 and
    `_prov_wage_rate_topcode_hr` = wage_nom_hr > limit / 1400, strict, null
    where the rate is null. Where the hourly flag is True, wage_nom_hr is set
    to limit / 1400 and wage_real_hr recomputed; the weekly wage is not capped.

    A year no group covers: flags null, no cap, and a warning, or an error if
    any key's `uncovered_years` is "error".

    Raises:
        ValueError: covering keys disagree on the multiplier in a year, or a
            group covers a year only partly.
    """
    limits = {
        year: _year_limit(context, topcode_key_groups, year)
        for year in df["survey_year"].drop_nulls().unique().to_list()
    }
    uncovered = sorted(y for y, v in limits.items() if v is None)
    if uncovered:
        message = f"no topcode threshold for survey year(s) {uncovered}"
        keys = [k for group in topcode_key_groups for k in group]
        if any(context.topcode[k].uncovered_years == "error" for k in keys):
            raise ValueError(f"wage_rate_topcode: {message}")
        log.warning("wage_rate_topcode_uncovered_years", years=uncovered)
    limit = pl.col("survey_year").replace_strict(
        {y: v[0] * v[1] for y, v in limits.items() if v is not None},
        default=None,
        return_dtype=pl.Float64,
    )
    df = df.with_columns(
        (pl.col("wage_nom_wk") > limit / 40).alias("_prov_wage_rate_topcode_wk"),
        (pl.col("wage_nom_hr") > limit / 1400).alias("_prov_wage_rate_topcode_hr"),
    )
    capped = pl.col("_prov_wage_rate_topcode_hr").fill_null(False)
    nominal = pl.when(capped).then(limit / 1400).otherwise(pl.col("wage_nom_hr"))
    return df.with_columns(
        nominal.alias("wage_nom_hr"),
        (nominal * pl.col(deflator_column)).alias("wage_real_hr"),
    )


def wage_bottom_code(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    deflator_key: str,
    deflator_column: str,
    dollar_year: int,
    weekly: float,
    hourly: float,
    suffix: str = "",
) -> pl.DataFrame:
    """Bottom-code flags (aa_clean §12.3, `clean7909km.do:588-604`; D-62).

    `wage_low_wk{suffix}` = wage_nom_wk x `deflator_column` < `weekly` x the
    `dollar_year` deflator of `deflator_key`, strict; `wage_low_hr{suffix}` the
    same with the uncapped hourly wage wage_nom_wk / usual_hours and `hourly`.
    The thresholds are the same in every survey year. Null where the rate,
    usual_hours or the deflator is null.
    """
    base = context.deflators[deflator_key].values[dollar_year]
    real_wk = pl.col("wage_nom_wk") * pl.col(deflator_column)
    real_hr = pl.when(pl.col("usual_hours") > 0).then(
        pl.col("wage_nom_wk") / pl.col("usual_hours")
    ).otherwise(None) * pl.col(deflator_column)
    return df.with_columns(
        (real_wk < weekly * base).alias(f"wage_low_wk{suffix}"),
        (real_hr < hourly * base).alias(f"wage_low_hr{suffix}"),
    )
