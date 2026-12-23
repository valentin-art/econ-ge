"""Bridges for CPS years before 1976, fitted on the 1976-78 donor frame (D-53, D-56)."""

import numpy as np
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


_HOURS_FLAG = "_prov_hours_bridge_imputed"
# Dummy -> (min, max) hours last week; 1-14 is the base (clean7678km.do:190-234).
_HOUR_BINS = {
    "hours0": (0, 0),
    "hours29": (15, 29),
    "hours34": (30, 34),
    "hours39": (35, 39),
    "hours40": (40, 40),
    "hours48": (41, 48),
    "hours59": (49, 59),
    "hours60": (60, float("inf")),
}
_TERMS = [
    *_HOUR_BINS,
    *[f"{d}_fulltime" for d in _HOUR_BINS],
    "fulltime",
    "NILF",
    "NILF_fulltime",
]
_CELL = ["sex", "race3"]


def _terms(df: pl.DataFrame) -> pl.DataFrame:
    """The regressors, null in a row with a missing input.

    Hours last week: AHRSWORKT 999 is 0 and 99 falls in 60+ (D-56); a code
    above 99 is null; NILF people have 0 hours whatever their AHRSWORKT, a null
    one included, so they are imputed and their donors stay in the fit
    (clean7678km.do:54, D-58).
    """
    code = pl.col("AHRSWORKT")
    hours = (
        pl.when(pl.col("nilf"))
        .then(0)
        .when(code == 999)
        .then(0)
        .when(code <= 99)
        .then(code)
        .cast(pl.Float64)
    )
    base = df.select(
        hours.alias("_hours"),
        pl.col("full_time_self").cast(pl.Float64).alias("fulltime"),
        pl.col("nilf").cast(pl.Float64).alias("NILF"),
    )
    dummies = [
        pl.col("_hours").is_between(lo, hi).cast(pl.Float64).alias(name)
        for name, (lo, hi) in _HOUR_BINS.items()
    ]
    return (
        base.with_columns(dummies)
        .with_columns(
            *[
                (pl.col(d) * pl.col("fulltime")).alias(f"{d}_fulltime")
                for d in _HOUR_BINS
            ],
            (pl.col("NILF") * pl.col("fulltime")).alias("NILF_fulltime"),
        )
        .select(_TERMS)
    )


def _complete(terms: pl.DataFrame) -> pl.Series:
    return terms.select(pl.all_horizontal(pl.all().is_not_null())).to_series()


def _invalid_codes(df: pl.DataFrame) -> int:
    code = pl.col("AHRSWORKT")
    return df.select(
        ((code > 99) & (code != 999) & ~pl.col("nilf").fill_null(False)).sum()
    ).item()


def _fit_cell(x: np.ndarray, y: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, list]:
    """Weighted least squares with the constant first; a term that does not raise
    the rank is omitted with coefficient 0 (Stata-like).
    """
    root = np.sqrt(w)[:, None]
    const = np.ones((len(y), 1))
    kept: list[int] = []
    for j in range(x.shape[1]):
        trial = np.hstack([const, x[:, [*kept, j]]]) * root
        if np.linalg.matrix_rank(trial) == len(kept) + 2:
            kept.append(j)
    design = np.hstack([const, x[:, kept]]) * root
    solved = np.linalg.lstsq(design, y * root[:, 0], rcond=None)[0]
    coefficients = np.zeros(x.shape[1] + 1)
    coefficients[0] = solved[0]
    coefficients[[j + 1 for j in kept]] = solved[1:]
    return coefficients, [j for j in range(x.shape[1]) if j not in kept]


def _fit_cells(donors: pl.DataFrame) -> tuple[list[dict], list[str]]:
    terms = _terms(donors)
    donors = pl.concat([donors, terms], how="horizontal").filter(_complete(terms))
    cells, warnings = [], []
    parts = donors.partition_by(_CELL, as_dict=True)
    for (sex, race3), part in sorted(parts.items()):
        coefficients, omitted = _fit_cell(
            part.select(_TERMS).to_numpy(),
            part["usual_hours"].to_numpy(),
            part["weight"].to_numpy(),
        )
        names = [_TERMS[j] for j in omitted]
        warnings += [
            f"impute_hours_aa_regression: cell (sex={sex}, race3={race3}) omits "
            f"term {name} (no rank gain); coefficient 0"
            for name in names
        ]
        cells.append(
            {
                "sex": sex,
                "race3": race3,
                "n": part.height,
                "coefficients": {
                    **dict(zip(_TERMS, coefficients[1:].tolist(), strict=True)),
                    "_cons": float(coefficients[0]),
                },
                "omitted": names,
            }
        )
    return cells, warnings


def _predict(df: pl.DataFrame, terms: pl.DataFrame, cells: list[dict]) -> np.ndarray:
    """Prediction per row of `df` from its sex x race3 cell; NaN without a cell."""
    x = terms.to_numpy()
    predicted = np.full(df.height, np.nan)
    for cell in cells:
        in_cell = (
            ((df["sex"] == cell["sex"]) & (df["race3"] == cell["race3"]))
            .fill_null(False)
            .to_numpy()
        )
        coef = np.array([cell["coefficients"][t] for t in _TERMS])
        predicted[in_cell] = cell["coefficients"]["_cons"] + x[in_cell] @ coef
    return predicted


def impute_hours_aa_regression(
    df: pl.DataFrame,
    context: CleaningContext,
    *,
    donor_key: str,
    first_observed_year: int,
) -> FunctionResult:
    """usual_hours before `first_observed_year` where WKSWORK2 is 1-6: the
    weighted OLS prediction of the 1976-78 donors' usual_hours on last-week
    hours brackets, full_time_self, nilf and their interactions, fitted per
    sex x race3 cell (aa_clean `clean7678km.do:190-234`), clipped to [1, 98]
    (D-56). The same formula for both sexes: aa_clean's extra constant for
    NILF men (`:201`) is not reproduced (D-57). A null input or a cell
    without donors gives null (`missing_input`, `no_cell` branches). Other
    rows are unchanged. `_prov_hours_bridge_imputed` is True where a
    prediction was used.

    Raises:
        ValueError: a pre-`first_observed_year` row without `donors[donor_key]`.
    """
    pre = pl.col("survey_year") < first_observed_year
    if not df.select(pre.any()).item():
        return FunctionResult(df.with_columns(pl.lit(False).alias(_HOURS_FLAG)))
    if donor_key not in context.donors:
        raise ValueError(f"impute_hours_aa_regression: no donor frame {donor_key!r}")

    donors = context.donors[donor_key].frame.filter(
        pl.col("weeks_worked").is_between(1, 52)
        & pl.col("sex").is_not_null()
        & pl.col("race3").is_not_null()
        & pl.col("WKSWORK2").is_between(1, 6)
        & pl.col("usual_hours").is_not_null()
        & (pl.col("weight") > 0)
    )
    cells, warnings = _fit_cells(donors)

    target = df.select(
        (pre & pl.col("WKSWORK2").is_between(1, 6)).fill_null(False)
    ).to_series()
    terms = _terms(df)
    complete = _complete(terms)
    invalid = _invalid_codes(df.filter(target)) + _invalid_codes(donors)
    if invalid:
        warnings.append(
            f"impute_hours_aa_regression: {invalid} row(s) have AHRSWORKT above 99 "
            "other than 999; treated as missing"
        )
    predicted = _predict(df, terms, cells)
    found = ~np.isnan(predicted)
    use = target.to_numpy() & complete.to_numpy()
    missing_input = int((target.to_numpy() & ~complete.to_numpy()).sum())
    no_cell = int((use & ~found).sum())
    if no_cell:
        warnings.append(
            f"impute_hours_aa_regression: {no_cell} row(s) have no donor cell; "
            "usual_hours is null"
        )
    imputed = use & found
    clipped = int((imputed & ((predicted < 1) | (predicted > 98))).sum())
    bridged = pl.Series(np.where(imputed, predicted.clip(1, 98), np.nan)).fill_nan(None)
    result = df.with_columns(
        pl.when(target)
        .then(bridged)
        .otherwise(pl.col("usual_hours"))
        .cast(pl.Float64)
        .alias("usual_hours"),
        pl.Series(_HOURS_FLAG, imputed),
    )
    return FunctionResult(
        result,
        warnings,
        branches={
            "clipped": clipped,
            "missing_input": missing_input,
            "no_cell": no_cell,
        },
        fits={"cells": cells},
    )
