"""Annual wage from its components, survey year 1988 onwards (D-59)."""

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
