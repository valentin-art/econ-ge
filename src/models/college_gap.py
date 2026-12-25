"""College / high-school log wage gap at fixed sex x experience weights (D-74)."""

from collections.abc import Mapping

import polars as pl

_CELL = ["sex", "pexp_bin"]


def _fixed_weights(wages: pl.DataFrame) -> pl.DataFrame:
    """A cell's share of the year's `weight_sum` over all `educ_group`, averaged over
    all years; a year without the cell counts as a zero share."""
    return (
        wages.group_by("income_year", *_CELL)
        .agg(pl.col("weight_sum").sum())
        .with_columns(
            share=pl.col("weight_sum") / pl.col("weight_sum").sum().over("income_year")
        )
        .group_by(_CELL)
        .agg(weight=pl.col("share").sum() / wages["income_year"].n_unique())
    )


def _group_means(
    wages: pl.DataFrame, weights: pl.DataFrame, ln_column: str, educ_group: int
) -> pl.DataFrame:
    """One education group by year; `fixed` rescales the weights to the cells with a
    wage."""
    ln_wage = pl.col(ln_column)
    return (
        # A null wage is a missing cell; polars would sum it as zero.
        wages.filter(pl.col("educ_group") == educ_group, ln_wage.is_not_null())
        .join(weights, on=_CELL)
        .group_by("income_year")
        .agg(
            fixed=(pl.col("weight") * ln_wage).sum() / pl.col("weight").sum(),
            raw=(pl.col("weight_sum") * ln_wage).sum() / pl.col("weight_sum").sum(),
            n_cells=pl.len().cast(pl.Int64),
        )
    )


def run(
    data: Mapping[str, pl.DataFrame], *, ln_column: str, college: int, high_school: int
) -> tuple[dict[str, pl.DataFrame], dict[str, float]]:
    """`gap` uses the fixed weights, `gap_raw` each group's own of the year.

    Args:
        data: `wages`, one row per income_year x sex x educ_group x pexp_bin.
        ln_column: the cell's mean log wage.
        college: `educ_group` code of the college group.
        high_school: `educ_group` code of the high-school group.

    Raises:
        ValueError: a year has no wage for one of the two groups.
    """
    wages = data["wages"]
    weights = _fixed_weights(wages)
    years = wages.select("income_year").unique()
    joined = (
        years.join(
            _group_means(wages, weights, ln_column, college),
            on="income_year",
            how="left",
        )
        .join(
            _group_means(wages, weights, ln_column, high_school),
            on="income_year",
            how="left",
            suffix="_hs",
        )
        .sort("income_year")
    )
    incomplete = joined.filter(
        pl.col("n_cells").is_null() | pl.col("n_cells_hs").is_null()
    )["income_year"].to_list()
    if incomplete:
        raise ValueError(f"no college or no high-school wage in {incomplete}")

    table = joined.select(
        "income_year",
        gap=pl.col("fixed") - pl.col("fixed_hs"),
        gap_raw=pl.col("raw") - pl.col("raw_hs"),
        n_missing_cells=2 * weights.height - pl.col("n_cells") - pl.col("n_cells_hs"),
    )
    diagnostics: dict[str, float] = {
        "n_years": table.height,
        "n_missing_cells": int(table["n_missing_cells"].sum()),
    }
    return {"college_gap": table}, diagnostics
