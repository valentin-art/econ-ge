"""College / high-school log wage gap at fixed weights (D-74, D-81, D-82, D-87)."""

from collections.abc import Mapping

import polars as pl

from src.models.predicted_wages import predict_wages

_CELL = ["sex", "pexp_bin"]


def _fixed_weights(
    source: pl.DataFrame, codes: list[int], cell_shares: str
) -> pl.DataFrame:
    """Weight of each `educ_group` x cell of `codes`: its own share (`own`), or the
    cell's share over all `educ_group` split among `codes` by their own (`common`).
    A share is of the year's `weight_sum`, averaged over the years of `source`; an
    absent row counts as zero."""
    shares = (
        source.with_columns(
            share=pl.col("weight_sum") / pl.col("weight_sum").sum().over("income_year")
        )
        .group_by("educ_group", *_CELL)
        .agg(share=pl.col("share").sum() / source["income_year"].n_unique())
    )
    # A predicted bin can be empty in every year; 0 / 0 would spoil the `common` split,
    # and both settings count such a cell as missing.
    side = shares.filter(pl.col("educ_group").is_in(codes)).filter(
        pl.col("share").sum().over(_CELL) > 0
    )
    if cell_shares == "own":
        return side.select("educ_group", *_CELL, weight="share")
    cells = shares.group_by(_CELL).agg(cell=pl.col("share").sum())
    return side.join(cells, on=_CELL).select(
        "educ_group",
        *_CELL,
        weight=pl.col("cell") * pl.col("share") / pl.col("share").sum().over(_CELL),
    )


def _group_means(
    wages: pl.DataFrame,
    source: pl.DataFrame,
    ln_column: str,
    codes: list[int],
    cell_shares: str,
) -> pl.DataFrame:
    """The codes taken together, by year; `fixed` rescales the weights to the rows
    with a wage."""
    ln_wage = pl.col(ln_column)
    return (
        # A null wage is a missing cell; polars would sum it as zero.
        wages.filter(ln_wage.is_not_null())
        .join(_fixed_weights(source, codes, cell_shares), on=["educ_group", *_CELL])
        .group_by("income_year")
        .agg(
            fixed=(pl.col("weight") * ln_wage).sum() / pl.col("weight").sum(),
            raw=(pl.col("weight_sum") * ln_wage).sum() / pl.col("weight_sum").sum(),
            n_cells=pl.len().cast(pl.Int64),
        )
    )


def _check_settings(
    wage_method: str, weights: str, cell_shares: str, max_experience: int
) -> None:
    if wage_method not in ("cell_means", "predicted"):
        raise ValueError(
            f"wage_method must be cell_means or predicted, got {wage_method!r}"
        )
    if weights not in ("wage_sample", "hours"):
        raise ValueError(f"weights must be wage_sample or hours, got {weights!r}")
    if cell_shares not in ("common", "own"):
        raise ValueError(f"cell_shares must be common or own, got {cell_shares!r}")
    if max_experience not in (39, 48):
        raise ValueError(f"max_experience must be 39 or 48, got {max_experience}")
    if wage_method == "cell_means" and max_experience == 48:
        raise ValueError("max_experience 48 needs wage_method predicted")


def _hours_by_bin(
    supply: pl.DataFrame, max_experience: int, bin_type: pl.DataType
) -> pl.DataFrame:
    """Hours of all workers as `weight_sum` of the ten-year bins."""
    return (
        supply.filter(pl.col("pexp_year") <= max_experience)
        .group_by(
            "income_year",
            "sex",
            "educ_group",
            pexp_bin=(pl.col("pexp_year") // 10 * 10).cast(bin_type),
        )
        .agg(weight_sum=pl.col("hours_total").sum())
    )


def _in_years(source: pl.DataFrame, weight_years: list[int] | None) -> pl.DataFrame:
    """The rows of `weight_years`, both ends included."""
    if weight_years is None:
        return source
    first, last = weight_years
    years = set(range(first, last + 1))
    missing = sorted(years - set(source["income_year"]))
    if not years or missing:
        raise ValueError(
            f"weight_years {weight_years}: empty or years {missing} are not in the "
            "weight source"
        )
    return source.filter(pl.col("income_year").is_between(first, last))


def _check_codes(wages: pl.DataFrame, ln_column: str, codes: list[int]) -> None:
    with_wage = wages.filter(pl.col(ln_column).is_not_null())
    for code in codes:
        present = with_wage.filter(pl.col("educ_group") == code)["income_year"]
        incomplete = sorted(set(wages["income_year"]) - set(present))
        if incomplete:
            raise ValueError(f"no wage for educ_group {code} in {incomplete}")


def run(
    data: Mapping[str, pl.DataFrame],
    *,
    ln_column: str,
    college: list[int],
    high_school: int,
    wage_method: str = "cell_means",
    weights: str = "wage_sample",
    weight_years: list[int] | None = None,
    cell_shares: str = "common",
    max_experience: int = 39,
    weight_column: str | None = None,
    quartic_groups: list[list[int]] | None = None,
) -> tuple[dict[str, pl.DataFrame], dict[str, float]]:
    """`gap` uses the fixed weights, `gap_raw` the wage sample's own of the year.

    Args:
        data: `wages`, one row per income_year x sex x educ_group x pexp_bin with
            `weight_sum` (`cell_means`), or the wage cells `predict_wages` reads
            (`predicted`). With `weights: hours` also `supply`: income_year, sex,
            educ_group, pexp_year, hours_total.
        ln_column: the cell's mean log wage.
        college: distinct `educ_group` codes of the college group.
        high_school: `educ_group` code of the high-school group.
        wage_method: `cell_means` or `predicted` (D-82).
        weights: the fixed shares come from the `wage_sample` or from `hours`.
        weight_years: `[first, last]` the shares are averaged over; None is all.
        cell_shares: `common`, both sides at the same sex x experience shares, or
            `own`, each at its own (D-87).
        max_experience: 39 or 48; 48 needs `predicted`.
        weight_column: the cell's weight in the regression of `predicted`.
        quartic_groups: codes that share a quartic in experience in `predicted`.

    Raises:
        ValueError: an unknown setting, a setting without what it needs, a year of
            `weight_years` absent from the weight source, `college` is empty or
            repeats a code, a year has no wage for one of the codes, or
            `predict_wages` rejects its input.
    """
    _check_settings(wage_method, weights, cell_shares, max_experience)
    if not college or len(set(college)) != len(college):
        raise ValueError(f"college must list distinct codes, got {college}")

    wages = data["wages"]
    if wage_method == "predicted":
        if weight_column is None or quartic_groups is None:
            raise ValueError("predicted needs weight_column and quartic_groups")
        wages = predict_wages(
            wages,
            ln_column=ln_column,
            weight_column=weight_column,
            quartic_groups=quartic_groups,
            max_experience=max_experience,
        )
        ln_column = "ln_wage"
    _check_codes(wages, ln_column, [*college, high_school])

    source = wages
    if weights == "hours":
        if "supply" not in data:
            raise ValueError("weights hours needs the input 'supply'")
        source = _hours_by_bin(data["supply"], max_experience, wages.schema["pexp_bin"])
    source = _in_years(source, weight_years)

    joined = (
        _group_means(wages, source, ln_column, college, cell_shares)
        .join(
            _group_means(wages, source, ln_column, [high_school], cell_shares),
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
