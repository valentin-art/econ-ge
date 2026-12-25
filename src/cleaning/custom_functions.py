"""A collection of custom functions for Functional steps."""

import polars as pl

from src.cleaning.context import CleaningContext
from src.cleaning.pre1976 import (
    bridge_weeks_aa_cell_means as bridge_weeks_aa_cell_means,
)
from src.cleaning.pre1976 import (
    impute_hours_aa_regression as impute_hours_aa_regression,
)
from src.cleaning.wages import (
    wage_allocation_from_components as wage_allocation_from_components,
)
from src.cleaning.wages import (
    wage_annual_from_components as wage_annual_from_components,
)
from src.cleaning.wages import wage_bottom_code as wage_bottom_code
from src.cleaning.wages import wage_rate_topcode as wage_rate_topcode
from src.cleaning.wages import wage_rates as wage_rates


def age_last_year(
    df: pl.DataFrame, context: CleaningContext, max_topcoded_age: int = 71
) -> pl.DataFrame:
    """Derives agely (age as of last year) from AGE: `age - 1`, capped at
    `max_topcoded_age` for anyone already at or above the cap this year -
    aa_clean's `agely=age-1 if 17<=age<=71; agely=71 if age>=72`
    (`clean7909km.do:107-108`).
    """
    return df.with_columns(
        (pl.col("AGE") - 1).clip(upper_bound=max_topcoded_age).alias("agely")
    )


def potential_experience(
    df: pl.DataFrame,
    context: CleaningContext,
    school_offset: int = 7,
    earliest_work_age: int = 17,
) -> pl.DataFrame:
    """pexp = max(min(age - educ_years - school_offset, age - earliest_work_age), 0)
    on survey age after the topcode (D-51; `clean7909km.do:103`,
    `cps_exper_post92.do:104`). Null `educ_years` gives null; no rounding.
    """
    age = pl.col("age").cast(pl.Float64)
    pexp = pl.min_horizontal(
        age - pl.col("educ_years") - school_offset, age - earliest_work_age
    )
    # min_horizontal skips nulls, so a null educ_years is restored explicitly.
    return df.with_columns(
        pl.when(pl.col("educ_years").is_null())
        .then(None)
        .otherwise(pexp.clip(lower_bound=0))
        .cast(pl.Float64)
        .alias("pexp")
    )


def survey_and_income_year(
    df: pl.DataFrame, context: CleaningContext, income_year_lag: int
) -> pl.DataFrame:
    """survey_year = YEAR; income_year = YEAR - `income_year_lag` (D-31).

    Raises:
        ValueError: a null YEAR is an input fault (D-19).
    """
    if df["YEAR"].null_count():
        raise ValueError("survey_and_income_year: YEAR has null values")
    return df.with_columns(
        pl.col("YEAR").cast(pl.Int16).alias("survey_year"),
        (pl.col("YEAR") - income_year_lag).cast(pl.Int16).alias("income_year"),
    )


def asec_core_columns(df: pl.DataFrame, context: CleaningContext) -> pl.DataFrame:
    """sex (Int8; SEX 1=male, 2=female, other codes null), its flag
    `_prov_core_demographics_sex_missing`, and weight = ASECWT unnormalized
    (D-32, D-27).
    """
    valid_sex = pl.col("SEX").is_in([1, 2]).fill_null(False)
    return df.with_columns(
        pl.when(valid_sex).then(pl.col("SEX")).cast(pl.Int8).alias("sex"),
        (~valid_sex).alias("_prov_core_demographics_sex_missing"),
        pl.col("ASECWT").cast(pl.Float64).alias("weight"),
    )


def split_sample_weight(
    df: pl.DataFrame,
    context: CleaningContext,
    year: int,
    share_hflag_0: float,
    share_hflag_1: float,
) -> pl.DataFrame:
    """Scales `weight` in survey `year` by the design share of each HFLAG part,
    since both parts carry weights for the whole population (D-71).

    Raises:
        ValueError: rows of `year` without an HFLAG column, or with HFLAG null
            or not 0/1.
    """
    in_year = pl.col("survey_year") == year
    if not df.select(in_year.any()).item():
        return df
    if "HFLAG" not in df.columns:
        raise ValueError(f"split_sample_weight: no HFLAG column in {year}")
    bad = df.filter(in_year & ~pl.col("HFLAG").is_in([0, 1]).fill_null(False))
    if len(bad):
        raise ValueError(
            f"split_sample_weight: {len(bad)} rows of {year} have HFLAG null or not 0/1"
        )
    share = (
        pl.when(in_year & (pl.col("HFLAG") == 0))
        .then(share_hflag_0)
        .when(in_year & (pl.col("HFLAG") == 1))
        .then(share_hflag_1)
        .otherwise(1.0)
    )
    return df.with_columns(pl.col("weight") * share)


def suffix_colliding_source_codes(
    df: pl.DataFrame, context: CleaningContext, columns: list[str]
) -> pl.DataFrame:
    """Renames each source code in `columns` to `<name>_SRC`, because DuckDB
    is case-insensitive and would collide with the core column (D-36).

    Raises:
        ValueError: a `_SRC` target name already exists.
    """
    mapping = {c: f"{c}_SRC" for c in columns}
    clash = sorted(set(mapping.values()) & set(df.columns))
    if clash:
        raise ValueError(f"suffix_colliding_source_codes: {clash} already exist")
    return df.rename(mapping)
