"""College / high-school log wage gap at fixed weights (D-74, D-81)."""

from collections.abc import Mapping

import polars as pl

_CELL = ["sex", "pexp_bin"]


def _fixed_weights(wages: pl.DataFrame, codes: list[int]) -> pl.DataFrame:
    """Weight of each `educ_group` x cell of `codes`: the cell's share over all
    `educ_group`, split among `codes` by their own shares. A share is of the year's
    `weight_sum`, averaged over all years; an absent row counts as zero."""
    shares = (
        wages.with_columns(
            share=pl.col("weight_sum") / pl.col("weight_sum").sum().over("income_year")
        )
        .group_by("educ_group", *_CELL)
        .agg(share=pl.col("share").sum() / wages["income_year"].n_unique())
    )
    cells = shares.group_by(_CELL).agg(cell=pl.col("share").sum())
    return (
        shares.filter(pl.col("educ_group").is_in(codes))
        .join(cells, on=_CELL)
        .select(
            "educ_group",
            *_CELL,
            weight=pl.col("cell") * pl.col("share") / pl.col("share").sum().over(_CELL),
        )
    )


def _group_means(wages: pl.DataFrame, ln_column: str, codes: list[int]) -> pl.DataFrame:
    """The codes taken together, by year; `fixed` rescales the weights to the rows
    with a wage."""
    ln_wage = pl.col(ln_column)
    return (
        # A null wage is a missing cell; polars would sum it as zero.
        wages.filter(ln_wage.is_not_null())
        .join(_fixed_weights(wages, codes), on=["educ_group", *_CELL])
        .group_by("income_year")
        .agg(
            fixed=(pl.col("weight") * ln_wage).sum() / pl.col("weight").sum(),
            raw=(pl.col("weight_sum") * ln_wage).sum() / pl.col("weight_sum").sum(),
            n_cells=pl.len().cast(pl.Int64),
        )
    )


def run(
    data: Mapping[str, pl.DataFrame],
    *,
    ln_column: str,
    college: list[int],
    high_school: int,
) -> tuple[dict[str, pl.DataFrame], dict[str, float]]:
    """`gap` uses the fixed weights, `gap_raw` each group's own of the year.

    Args:
        data: `wages`, one row per income_year x sex x educ_group x pexp_bin.
        ln_column: the cell's mean log wage.
        college: distinct `educ_group` codes of the college group.
        high_school: `educ_group` code of the high-school group.

    Raises:
        ValueError: `college` is empty or repeats a code, or a year has no wage for
            one of the codes.
    """
    if not college or len(set(college)) != len(college):
        raise ValueError(f"college must list distinct codes, got {college}")
    wages = data["wages"]
    with_wage = wages.filter(pl.col(ln_column).is_not_null())
    for code in [*college, high_school]:
        present = with_wage.filter(pl.col("educ_group") == code)["income_year"]
        incomplete = sorted(set(wages["income_year"]) - set(present))
        if incomplete:
            raise ValueError(f"no wage for educ_group {code} in {incomplete}")

    joined = (
        _group_means(wages, ln_column, college)
        .join(
            _group_means(wages, ln_column, [high_school]),
            on="income_year",
            suffix="_hs",
        )
        .sort("income_year")
    )
    n_pairs = (len(college) + 1) * wages.select(_CELL).n_unique()
    table = joined.select(
        "income_year",
        gap=pl.col("fixed") - pl.col("fixed_hs"),
        gap_raw=pl.col("raw") - pl.col("raw_hs"),
        n_missing_cells=n_pairs - pl.col("n_cells") - pl.col("n_cells_hs"),
    )
    diagnostics: dict[str, float] = {
        "n_years": table.height,
        "n_missing_cells": int(table["n_missing_cells"].sum()),
    }
    return {"college_gap": table}, diagnostics
