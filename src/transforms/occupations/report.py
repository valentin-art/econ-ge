"""Diagnostics of the occupation mapping in CPS silver (D-116, D-118).

Every report is computed from `occupation_cells` of the survey years, concatenated.
`variable` is `OCC` (this year's occupation) or `OCCLY` (last year's).
"""

import polars as pl

EMPLOYED = pl.col("EMPSTAT").is_in([10, 12])
# variable -> (its workers, suffix of the silver columns)
VARIABLES = {
    "OCC": (EMPLOYED, ""),
    "OCCLY": (pl.col("WKSWORK2").is_between(1, 6), "_ly"),
}
SILVER_COLUMNS = [
    "survey_year",
    "weight",
    "EMPSTAT",
    "WKSWORK2",
    "OCC",
    "OCCLY",
    "occ1990dd",
    "occ1990dd_ly",
    "occ_class",
    "occ_group",
    "occ_group_ly",
]
OCC_GROUPS = [1, 2, 3, 4, 5]
CRITERIA = ["routes", "census2018", "tp59", "any"]
TOP_JUMPS = 20


def occupation_cells(silver: pl.LazyFrame) -> pl.LazyFrame:
    """Workers `n` and `weight` by year, variable, class, source code and mapping."""
    keys = ["year", "variable", "occ_class", "code", "occ1990dd", "occ_group"]
    return pl.concat(
        silver.filter(universe)
        .select(
            pl.col("survey_year").cast(pl.Int64).alias("year"),
            pl.lit(variable).alias("variable"),
            pl.col("occ_class").cast(pl.String),
            pl.col(variable).cast(pl.Int64).alias("code"),
            pl.col(f"occ1990dd{suffix}").cast(pl.Int64).alias("occ1990dd"),
            pl.col(f"occ_group{suffix}").cast(pl.Int64).alias("occ_group"),
            "weight",
        )
        .group_by(keys)
        .agg(pl.len().alias("n"), pl.col("weight").sum())
        for variable, (universe, suffix) in VARIABLES.items()
    )


def _weight_share(rows: pl.Expr) -> pl.Expr:
    return pl.col("weight").filter(rows).sum() / pl.col("weight").sum()


def coverage(cells: pl.DataFrame) -> pl.DataFrame:
    """Weighted share of workers with `occ1990dd` and with `occ_group`."""
    return (
        cells.group_by("year", "variable", "occ_class")
        .agg(
            pl.col("n").sum(),
            _weight_share(pl.col("occ1990dd").is_not_null()).alias("share_occ1990dd"),
            _weight_share(pl.col("occ_group").is_not_null()).alias("share_occ_group"),
        )
        .sort("year", "variable", "occ_class")
    )


def classification_changes(cells: pl.DataFrame) -> list[int]:
    """Years whose `occ_class` differs from that of the previous survey year."""
    years = (
        cells.group_by("year")
        .agg(pl.col("occ_class").drop_nulls().first())
        .sort("year")
    )
    changed = pl.col("occ_class").ne_missing(pl.col("occ_class").shift())
    return years.filter(changed & (pl.int_range(pl.len()) > 0))["year"].to_list()


def _shares(cells: pl.DataFrame, column: str, values: pl.DataFrame) -> pl.DataFrame:
    """Share of each of `values` among workers with a `column`, and its change.

    A year without any such worker has no rows, so the change is against the
    previous year that has them.
    """
    known = cells.filter(pl.col(column).is_not_null())
    shares = (
        known.group_by("variable", "year", column)
        .agg(pl.col("weight").sum())
        .with_columns(
            (pl.col("weight") / pl.col("weight").sum().over("variable", "year")).alias(
                "share"
            )
        )
    )
    return (
        known.select("variable", "year")
        .unique()
        .join(values, how="cross")
        .join(shares, on=["variable", "year", column], how="left")
        .with_columns(pl.col("share").fill_null(0.0))
        .sort("variable", column, "year")
        .with_columns(
            pl.col("share").shift().over("variable", column).alias("share_before")
        )
        .with_columns((pl.col("share") - pl.col("share_before")).alias("change"))
    )


def group_shares(cells: pl.DataFrame) -> pl.DataFrame:
    """Shares of the five groups among workers with a group."""
    groups = pl.DataFrame({"occ_group": OCC_GROUPS}, schema={"occ_group": pl.Int64})
    return (
        _shares(cells, "occ_group", groups)
        .with_columns(
            pl.col("year")
            .is_in(classification_changes(cells))
            .alias("classification_change")
        )
        .select(
            "year",
            "variable",
            "occ_group",
            "share",
            "change",
            "classification_change",
        )
        .sort("year", "variable", "occ_group")
    )


def code_jumps(cells: pl.DataFrame) -> pl.DataFrame:
    """The `TOP_JUMPS` `occ1990dd` codes that change most at each classification change.

    1968 has none: the years before it have no `occ1990dd` to compare with.
    """
    changes = classification_changes(cells)
    codes = cells.select("occ1990dd").drop_nulls().unique()
    return (
        _shares(cells, "occ1990dd", codes)
        # A code absent on both sides is not a jump; no year before, no change.
        .filter(
            pl.col("year").is_in(changes),
            pl.col("change").is_not_null(),
            (pl.col("share") > 0) | (pl.col("share_before") > 0),
        )
        .sort(
            "year",
            "variable",
            pl.col("change").abs(),
            "occ1990dd",
            descending=[False, False, True, False],
        )
        .group_by("year", "variable", maintain_order=True)
        .head(TOP_JUMPS)
        .select(
            "year",
            "variable",
            "occ1990dd",
            "share_before",
            pl.col("share").alias("share_after"),
            "change",
        )
    )


def ambiguity(cells: pl.DataFrame, code_table: pl.DataFrame) -> pl.DataFrame:
    """Share flagged true, false and null among workers with an `occ1990dd`.

    The flags come from the code table by year and source code; a code without a
    row is null (D-118).
    """
    flags = [f"ambiguous_{criterion}" for criterion in CRITERIA]
    by_year = code_table.select(
        pl.int_ranges("start_year", pl.col("end_year") + 1).alias("year"),
        pl.col("code").cast(pl.Int64),
        pl.col(flags).cast(pl.Boolean),
    ).explode("year")
    flagged = cells.filter(pl.col("occ1990dd").is_not_null()).join(
        by_year, on=["year", "code"], how="left"
    )
    return pl.concat(
        flagged.group_by("year", "variable").agg(
            pl.lit(criterion).alias("criterion"),
            _weight_share(pl.col(flag).eq(True)).alias("share_true"),
            _weight_share(pl.col(flag).eq(False)).alias("share_false"),
            _weight_share(pl.col(flag).is_null()).alias("share_null"),
        )
        for criterion, flag in zip(CRITERIA, flags, strict=True)
    ).sort("year", "variable", "criterion")
