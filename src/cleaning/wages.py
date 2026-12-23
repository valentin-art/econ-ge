"""Annual wage from its components (D-59); weekly and hourly wage rates (D-60, D-61)."""

import polars as pl

from src.cleaning.context import CleaningContext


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
    job = pl.col("wage_longest_job_nom")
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
