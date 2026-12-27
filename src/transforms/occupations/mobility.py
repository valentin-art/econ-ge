"""Occupational mobility of the employed in CPS silver (D-120).

Both measures count a change of code and, separately, of group: `n` is people with both
sides known, `share_moved` the weighted share whose two sides differ.
"""

import polars as pl

from src.transforms.occupations.report import EMPLOYED, classification_changes

SILVER_COLUMNS = [
    "survey_year",
    "CPSIDP",
    "sex",
    "age",
    "weight",
    "EMPSTAT",
    "occ_class",
    "occ1990dd",
    "occ1990dd_ly",
    "occ_group",
    "occ_group_ly",
]
VARIABLES = ["occ1990dd", "occ_group"]
SCHEMA = {
    "measure": pl.String,
    "year": pl.Int64,
    "previous_year": pl.Int64,
    "variable": pl.String,
    "n": pl.Int64,
    "share_moved": pl.Float64,
}


def _row(
    pairs: pl.DataFrame,
    measure: str,
    year: int,
    previous_year: int | None,
    variable: str,
) -> pl.DataFrame:
    """One row from the columns `before`, `after` and `weight`."""
    both = pairs.drop_nulls(["before", "after"])
    moved = both.filter(pl.col("before") != pl.col("after"))
    share = (
        float(moved["weight"].sum()) / float(both["weight"].sum())
        if both.height
        else None
    )
    values = [measure, year, previous_year, variable, both.height, share]
    return pl.DataFrame([values], schema=SCHEMA, orient="row")


def within_interview(silver: pl.DataFrame, year: int) -> pl.DataFrame:
    """Last year's occupation against this year's, for one survey."""
    employed = silver.filter(EMPLOYED)
    return pl.concat(
        _row(
            employed.select(
                pl.col(f"{variable}_ly").alias("before"),
                pl.col(variable).alias("after"),
                "weight",
            ),
            "within_interview",
            year,
            None,
            variable,
        )
        for variable in VARIABLES
    )


def _linkable(silver: pl.DataFrame) -> pl.DataFrame:
    """The employed with a `CPSIDP` that names one person of the survey."""
    person = pl.col("CPSIDP")
    identified = silver.with_columns(person.cast(pl.Int64)).filter(
        person.is_not_null() & (person != 0) & person.is_unique()
    )
    return identified.filter(EMPLOYED)


def between_surveys(
    earlier: pl.DataFrame, later: pl.DataFrame, year: int
) -> pl.DataFrame:
    """The same people in the surveys of `year - 1` and `year`, with the weight of
    the earlier one.
    """
    pairs = (
        _linkable(earlier)
        .join(_linkable(later), on=["CPSIDP", "sex"], suffix="_later")
        .filter(
            (
                pl.col("age_later").cast(pl.Int64) - pl.col("age").cast(pl.Int64)
            ).is_between(0, 2)
        )
    )
    return pl.concat(
        _row(
            pairs.select(
                pl.col(variable).alias("before"),
                pl.col(f"{variable}_later").alias("after"),
                "weight",
            ),
            "between_surveys",
            year,
            year - 1,
            variable,
        )
        for variable in VARIABLES
    )


def mark_classification_changes(
    rows: pl.DataFrame, classes: pl.DataFrame
) -> pl.DataFrame:
    """`classification_change` by `year`, from the `year` and `occ_class` of `classes`."""
    return rows.with_columns(
        pl.col("year")
        .is_in(classification_changes(classes))
        .alias("classification_change")
    ).sort("measure", "year", "variable", descending=[True, False, False])
