"""A collection of custom functions for Functional steps."""

import polars as pl

from src.cleaning.context import CleaningContext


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


def bridge_weeks_pre_1976(
    df: pl.DataFrame, context: CleaningContext
) -> tuple[pl.DataFrame, list[str]]:
    """Derives weeks_worked: WKSWORK1 where present; for YEAR<1976 (where
    WKSWORK1 is always null and only the bracketed WKSWORK2 exists), the
    mean WKSWORK1 within the record's own FEMALE/RACE/WKSWORK2 cell, fit
    from this same DataFrame's own 1976-78 rows - ports aa_clean's
    clean7678km.do:132-140 (fit) + clean6275km.do:142-151 (apply).

    FEMALE/RACE are assumed already produced upstream; this function only
    reads them, it never derives sex/race groups itself.

    Requires the input DataFrame to actually contain 1976-78 rows to fit
    from - called on a purely pre-1976 slice (e.g. a single year's bronze
    file on its own), every bridged value comes out null, since the fit
    population is empty; that case is reported back as a warning rather
    than raised, since processing a single year's bronze file on its own
    is a legitimate, if incomplete, way to call this. For YEAR>=1976 this
    always just returns WKSWORK1, independent of the fit.
    """

    TEMP = "_bracket_mean"
    if TEMP in df.columns:
        raise ValueError(
            f"bridge_weeks_pre_1976: input already has reserved column {TEMP!r}"
        )
    group_means = (
        df.filter(pl.col("YEAR").is_between(1976, 1978))
        .group_by(["FEMALE", "RACE", "WKSWORK2"])
        .agg(pl.col("WKSWORK1").mean().cast(pl.Float64).alias(TEMP))
    )

    n_pre_1976 = df.filter(pl.col("YEAR") < 1976).height
    warnings: list[str] = []
    if n_pre_1976 and group_means.is_empty():
        warnings.append(
            "bridge_weeks_pre_1976: no 1976-1978 rows in the input frame to fit "
            f"bracket means from; all {n_pre_1976} pre-1976 row(s) get a null "
            "weeks_worked"
        )

    result = (
        df.join(
            group_means,
            on=["FEMALE", "RACE", "WKSWORK2"],
            how="left",
            maintain_order="left",
        )
        .with_columns(
            pl.when(pl.col("YEAR") < 1976)
            .then(pl.coalesce([pl.col("WKSWORK1").cast(pl.Float64), pl.col(TEMP)]))
            .otherwise(pl.col("WKSWORK1").cast(pl.Float64))
            .alias("weeks_worked")
        )
        .drop(TEMP)
    )
    return result, warnings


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
