"""Katz-Murphy equation: the college gap on relative supply and a time trend (D-85)."""

from collections.abc import Mapping
from typing import Any

import numpy as np
import polars as pl

from src.models.college_gap import run as college_gap
from src.models.relative_supply import relative_supply

# Trend terms by name (AA do-file for Table 8, lines 41-64).
_TRENDS = {
    "linear": ["time"],
    "post1992": ["time", "time_post_1992"],
    "quadratic": ["time", "time_sq_100"],
    "cubic": ["time", "time_sq_100", "time_cu_1000"],
}


def _columns() -> dict[str, pl.Expr]:
    """Every regressor; `time` counts from 1962."""
    time = (pl.col("income_year") - 1962).cast(pl.Float64)
    return {
        "constant": pl.lit(1.0),
        "supply": pl.col("ln_supply"),
        "time": time,
        "time_post_1992": (pl.col("income_year") - 1992).clip(lower_bound=0),
        "time_sq_100": time**2 / 100,
        "time_cu_1000": time**3 / 1000,
    }


def _ols(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Coefficients, conventional standard errors and R-squared."""
    n, k = x.shape
    if n <= k or np.linalg.matrix_rank(x) < k:
        raise ValueError(f"cannot estimate {k} coefficients from {n} years")
    q, r = np.linalg.qr(x)
    r_inv = np.linalg.inv(r)
    beta = r_inv @ (q.T @ y)
    rss = ((y - x @ beta) ** 2).sum()
    std_error = np.sqrt(rss / (n - k) * (r_inv**2).sum(axis=1))
    return beta, std_error, float(1 - rss / ((y - y.mean()) ** 2).sum())


def _regression(
    series: pl.DataFrame,
    *,
    name: str,
    years: list[int],
    trend: str,
    published: Mapping[str, float] | None = None,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The estimates of one window and its fitted values over every year."""
    if trend not in _TRENDS:
        raise ValueError(f"{name}: unknown trend {trend!r}")
    terms = ["constant", "supply", *_TRENDS[trend]]
    published = published or {}
    if unknown := sorted(set(published) - set(terms)):
        raise ValueError(f"{name}: published terms {unknown} are not in the regression")
    first, last = years
    missing = sorted(set(range(first, last + 1)) - set(series["income_year"]))
    if missing:
        raise ValueError(f"{name}: no gap or supply in {missing}")

    columns = _columns()
    x = series.select(**{term: columns[term] for term in terms}).to_numpy()
    y = series["gap"].to_numpy()
    in_window = series["income_year"].is_between(first, last).to_numpy()
    beta, std_error, r_squared = _ols(x[in_window], y[in_window])

    estimates = pl.DataFrame(
        {
            "regression": name,
            "first_year": first,
            "last_year": last,
            "trend": trend,
            "term": terms,
            "estimate": beta,
            "std_error": std_error,
            "published": pl.Series(
                [published.get(term) for term in terms], dtype=pl.Float64
            ),
            "n_obs": int(in_window.sum()),
            "r_squared": r_squared,
        }
    )
    fit = series.select(
        pl.lit(name).alias("regression"),
        "income_year",
        "gap",
        "ln_supply",
        fitted=pl.Series(x @ beta),
        in_window=pl.Series(in_window),
    )
    return estimates, fit


def run(
    data: Mapping[str, pl.DataFrame],
    *,
    max_experience: int,
    gap: Mapping[str, Any],
    supply: Mapping[str, Any],
    regressions: list[Mapping[str, Any]],
) -> tuple[dict[str, pl.DataFrame], dict[str, float]]:
    """OLS of the college gap on relative supply and a trend, per window.

    Args:
        data: what `college_gap.run` reads; its `supply` also feeds `relative_supply`.
        max_experience: 39 or 48, for both series.
        gap: the other params of `college_gap.run`.
        supply: the other params of `relative_supply`.
        regressions: each with `name`, `years: [first, last]`, `trend` (`linear`,
            `post1992`, `quadratic` or `cubic`) and optionally `published` (term to
            number).

    Returns:
        Tables `katz_murphy_estimates` and `katz_murphy_fit` (every year with both
        series), and `sigma_<name>` and `max_hours_share_no_wage`.

    Raises:
        ValueError: a repeated name, an unknown trend or published term, a year of a
            window without both series, a rank-deficient regression or no degrees of
            freedom, or a series rejects its input.
    """
    names = [regression["name"] for regression in regressions]
    if len(set(names)) != len(names):
        raise ValueError(f"regression names repeat: {names}")

    gaps = college_gap(data, max_experience=max_experience, **gap)[0]["college_gap"]
    supplies = relative_supply(data["supply"], max_experience=max_experience, **supply)
    series = (
        gaps.select("income_year", "gap")
        .join(supplies, on="income_year")
        .sort("income_year")
    )

    results = [_regression(series, **regression) for regression in regressions]
    estimates = pl.concat([result[0] for result in results])
    supply_terms = estimates.filter(pl.col("term") == "supply")
    diagnostics = {
        f"sigma_{name}": -1 / estimate
        for name, estimate in supply_terms.select("regression", "estimate").iter_rows()
    }
    diagnostics["max_hours_share_no_wage"] = series["hours_share_no_wage"].max()
    tables = {
        "katz_murphy_estimates": estimates,
        "katz_murphy_fit": pl.concat([result[1] for result in results]),
    }
    return tables, diagnostics
