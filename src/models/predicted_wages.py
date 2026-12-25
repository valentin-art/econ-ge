"""Composition-adjusted log wages from a regression per year and sex (D-82)."""

from collections import Counter

import numpy as np
import polars as pl

_GROUP = ["income_year", "sex"]
# Black and other; white is the base and the race predicted for.
_RACE_DUMMIES = [2, 3]
# Experience enters as a share of the most the marts carry: a quartic in years up to
# 48 looks rank-deficient to the solver.
_SCALE = 48


def _design(
    educ: np.ndarray,
    pexp: np.ndarray,
    codes: list[int],
    quartic_groups: list[list[int]],
) -> np.ndarray:
    """A dummy per code, then a quartic in experience per group of codes."""
    x = pexp / _SCALE
    dummies = [educ == code for code in codes]
    quartics = [
        np.isin(educ, group) * x**power
        for group in quartic_groups
        for power in range(1, 5)
    ]
    return np.column_stack(dummies + quartics).astype(float)


def _fit(
    cells: pl.DataFrame,
    ln_column: str,
    weight_column: str,
    codes: list[int],
    quartic_groups: list[list[int]],
) -> np.ndarray | None:
    """Coefficients without the race dummies; None if rank-deficient."""
    base = _design(
        cells["educ_group"].to_numpy(),
        cells["pexp_year"].to_numpy(),
        codes,
        quartic_groups,
    )
    race = cells["race3"].to_numpy()
    dummies = [race == code for code in _RACE_DUMMIES if (race == code).any()]
    x = np.column_stack([base, *dummies])
    root = np.sqrt(cells[weight_column].to_numpy())
    beta, _, rank, _ = np.linalg.lstsq(
        x * root[:, None], cells[ln_column].to_numpy() * root, rcond=None
    )
    if rank < x.shape[1]:
        return None
    return beta[: base.shape[1]]


def predict_wages(
    cells: pl.DataFrame,
    *,
    ln_column: str,
    weight_column: str,
    quartic_groups: list[list[int]],
    max_experience: int,
) -> pl.DataFrame:
    """Predicted log wage of a white worker at the middle of each experience bin.

    Args:
        cells: income_year, sex, educ_group, race3, pexp_year, `ln_column` and
            `weight_column`.
        ln_column: the cell's mean log wage; cells without one are left out.
        weight_column: the cell's weight in the regression.
        quartic_groups: `educ_group` codes that share a quartic in experience.
        max_experience: 39 or 48; 48 adds the bin 40.

    Returns:
        income_year, sex, educ_group, pexp_bin, ln_wage, weight_sum (the bin's
        `weight_column` over races, 0 when empty).

    Raises:
        ValueError: `max_experience` is neither 39 nor 48, `quartic_groups` does not
            cover every code of the data exactly once, or a year and sex has a
            rank-deficient regression.
    """
    if max_experience not in (39, 48):
        raise ValueError(f"max_experience must be 39 or 48, got {max_experience}")
    listed = [code for group in quartic_groups for code in group]
    if Counter(listed) != Counter(cells["educ_group"].unique().to_list()):
        raise ValueError(
            f"quartic_groups {quartic_groups} must cover every educ_group of the data "
            f"exactly once, got {cells['educ_group'].unique().sort().to_list()}"
        )

    codes = sorted(listed)
    bins = np.arange(0, max_experience, 10)
    educ = np.repeat(codes, len(bins))
    pexp_bin = np.tile(bins, len(codes))
    points = _design(educ, pexp_bin + 5, codes, quartic_groups)
    grid = pl.DataFrame(
        {"educ_group": educ, "pexp_bin": pexp_bin},
        schema={"educ_group": cells.schema["educ_group"], "pexp_bin": pl.Int64},
    )

    predictions = []
    for (year, sex), group in cells.partition_by(_GROUP, as_dict=True).items():
        rows = group.filter(
            pl.col("pexp_year") <= max_experience, pl.col(ln_column).is_not_null()
        )
        beta = _fit(rows, ln_column, weight_column, codes, quartic_groups)
        if beta is None:
            raise ValueError(f"rank-deficient wage regression in {year}, sex {sex}")
        predictions.append(
            grid.select(
                pl.lit(year, cells.schema["income_year"]).alias("income_year"),
                pl.lit(sex, cells.schema["sex"]).alias("sex"),
                "educ_group",
                "pexp_bin",
                ln_wage=pl.Series(points @ beta),
            )
        )

    keys = [*_GROUP, "educ_group", "pexp_bin"]
    # Bins above the limit are not in the grid, so the left join drops them.
    weights = cells.group_by(
        *_GROUP,
        "educ_group",
        pexp_bin=(pl.col("pexp_year") // 10 * 10).cast(pl.Int64),
    ).agg(weight_sum=pl.col(weight_column).sum())
    return (
        pl.concat(predictions)
        .join(weights, on=keys, how="left")
        .with_columns(pl.col("weight_sum").fill_null(0))
        .sort(keys)
    )
