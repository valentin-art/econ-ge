"""Bridges for CPS years before 1976, fitted on the 1976-78 donor frame (D-53, D-56)."""

import polars as pl

from src.cleaning.context import CleaningContext
from src.cleaning.steps.function_step import FunctionResult

_KEYS = ["sex", "race3", "WKSWORK2"]
# WKSWORK2 code -> (min, max) weeks of its bracket.
_BRACKETS = {
    1: (1, 13),
    2: (14, 26),
    3: (27, 39),
    4: (40, 47),
    5: (48, 49),
    6: (50, 52),
}
_FLAG = "_prov_weeks_bridge_imputed"


def bridge_weeks_aa_cell_means(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    donor_key: str,
    first_observed_year: int,
) -> FunctionResult:
    """weeks_worked before `first_observed_year` from WKSWORK2: 1-6 gives the
    unweighted donor mean of weeks_worked in the sex x race3 x WKSWORK2 cell
    (aa_clean `clean7678km.do:134-140`), 0 gives 0, 9 and null give null.
    A row with no donor cell is null (`no_cell` branch, warning). Later years
    are unchanged. `_prov_weeks_bridge_imputed` is True where a cell mean was
    used. `donor_bracket_mismatch` counts donors outside their code's bracket.

    Raises:
        ValueError: a pre-`first_observed_year` row without `donors[donor_key]`.
    """
    pre = pl.col("survey_year") < first_observed_year
    if not df.select(pre.any()).item():
        return FunctionResult(df.with_columns(pl.lit(False).alias(_FLAG)))
    if donor_key not in context.donors:
        raise ValueError(f"bridge_weeks_aa_cell_means: no donor frame {donor_key!r}")

    donors = context.donors[donor_key].frame.filter(
        pl.col("weeks_worked").is_between(1, 52)
        & pl.col("sex").is_not_null()
        & pl.col("race3").is_not_null()
        & pl.col("WKSWORK2").is_between(1, 6)
    )
    lows = pl.col("WKSWORK2").replace_strict({k: v[0] for k, v in _BRACKETS.items()})
    highs = pl.col("WKSWORK2").replace_strict({k: v[1] for k, v in _BRACKETS.items()})
    mismatch = donors.select(
        ((pl.col("weeks_worked") < lows) | (pl.col("weeks_worked") > highs)).sum()
    ).item()
    cells = (
        donors.group_by(_KEYS)
        .agg(
            pl.col("weeks_worked").mean().alias("_cell_mean"),
            pl.len().alias("n"),
        )
        .sort(_KEYS)
    )

    code = pl.col("WKSWORK2")
    bracketed = code.is_between(1, 6)
    joined = df.join(
        cells.select([*_KEYS, "_cell_mean"]),
        on=_KEYS,
        how="left",
        maintain_order="left",
    )
    bridged = (
        pl.when(~pre)
        .then(pl.col("weeks_worked"))
        .when(code == 0)
        .then(pl.lit(0.0))
        .when(bracketed)
        .then(pl.col("_cell_mean"))
        .cast(pl.Float64)
        .alias("weeks_worked")
    )
    result = joined.with_columns(
        bridged,
        (pre & bracketed & pl.col("_cell_mean").is_not_null()).alias(_FLAG),
    ).drop("_cell_mean")

    no_cell = joined.select(
        (pre & bracketed & pl.col("_cell_mean").is_null()).sum()
    ).item()
    warnings = []
    if no_cell:
        warnings.append(
            f"bridge_weeks_aa_cell_means: {no_cell} row(s) have no donor cell; "
            "weeks_worked is null"
        )
    return FunctionResult(
        result,
        warnings,
        branches={"donor_bracket_mismatch": mismatch, "no_cell": no_cell},
        fits={
            "cells": [
                {
                    "sex": r["sex"],
                    "race3": r["race3"],
                    "WKSWORK2": r["WKSWORK2"],
                    "mean": r["_cell_mean"],
                    "n": r["n"],
                }
                for r in cells.to_dicts()
            ]
        },
    )
