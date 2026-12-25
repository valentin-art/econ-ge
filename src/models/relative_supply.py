"""College / high-school relative supply in efficiency units (D-84)."""

from collections.abc import Mapping

import polars as pl

_CELL = ["sex", "educ_group", "pexp_year"]
# Men with high school and 10 years of experience (AA effunit-supplies-exp-byexp).
_BASE = (pl.col("sex") == 1) & (pl.col("educ_group") == 2) & (pl.col("pexp_year") == 10)


def _check_settings(
    supply: pl.DataFrame,
    efficiency: str,
    college_share: Mapping[int, float],
    max_experience: int,
) -> None:
    if efficiency not in ("average", "annual"):
        raise ValueError(f"efficiency must be average or annual, got {efficiency!r}")
    if max_experience not in (39, 48):
        raise ValueError(f"max_experience must be 39 or 48, got {max_experience}")
    codes = set(supply["educ_group"])
    if set(college_share) != codes:
        raise ValueError(
            f"college_share has codes {set(college_share)}, the data has {codes}"
        )
    if not all(0 <= share <= 1 for share in college_share.values()):
        raise ValueError(f"college_share must be within [0, 1], got {college_share}")


def _in_years(rows: pl.DataFrame, wage_years: list[int] | None) -> pl.DataFrame:
    """The rows of `wage_years`, both ends included."""
    if wage_years is None:
        return rows
    first, last = wage_years
    years = set(range(first, last + 1))
    missing = sorted(years - set(rows["income_year"]))
    if not years or missing:
        raise ValueError(
            f"wage_years {wage_years}: empty or years {missing} are not in the data"
        )
    return rows.filter(pl.col("income_year").is_between(first, last))


def _relative_wages(rows: pl.DataFrame, wage_column: str) -> pl.DataFrame:
    """`unit` is the cell's wage over the base cell's wage of the same year."""
    base = rows.filter(_BASE & pl.col(wage_column).is_not_null()).select(
        "income_year", base=pl.col(wage_column)
    )
    missing = sorted(set(rows["income_year"]) - set(base["income_year"]))
    if missing:
        raise ValueError(f"no base wage (sex 1, educ_group 2, pexp 10) in {missing}")
    return rows.join(base, on="income_year").with_columns(
        unit=pl.col(wage_column) / pl.col("base")
    )


def _with_units(
    rows: pl.DataFrame,
    wage_column: str,
    efficiency: str,
    wage_years: list[int] | None,
) -> pl.DataFrame:
    """`rows` with the efficiency `unit` of each, null for a cell without one."""
    if efficiency == "annual":
        return _relative_wages(rows, wage_column)
    units = (
        _relative_wages(_in_years(rows, wage_years), wage_column)
        .group_by(_CELL)
        .agg(unit=pl.col("unit").mean())
    )
    return rows.join(units, on=_CELL, how="left")


def relative_supply(
    supply: pl.DataFrame,
    *,
    wage_column: str,
    efficiency: str,
    college_share: Mapping[int, float],
    max_experience: int,
    wage_years: list[int] | None = None,
) -> pl.DataFrame:
    """Log ratio of college to high-school hours in efficiency units, by year.

    Args:
        supply: one row per income_year x sex x educ_group x pexp_year with
            hours_total and `wage_column`.
        wage_column: the cell's mean wage in levels, null without a priced worker.
        efficiency: `average` averages a cell's relative wage over `wage_years`,
            `annual` takes the year's own (D-84).
        college_share: the college part of each `educ_group` code, the rest is high
            school.
        max_experience: 39 or 48.
        wage_years: `[first, last]` averaged over, None is all; `annual` ignores it.

    Returns:
        income_year, ln_supply, hours_share_no_wage (share of the year's hours in
        cells without a unit), sorted by income_year.

    Raises:
        ValueError: an unknown setting, `college_share` not matching the codes of
            the data or outside [0, 1], a year of `wage_years` absent from the data,
            or a used year without the base wage.
    """
    _check_settings(supply, efficiency, college_share, max_experience)
    rows = supply.filter(pl.col("pexp_year") <= max_experience)
    # YAML mixes ints and floats, which polars refuses in one mapping.
    shares = {code: float(share) for code, share in college_share.items()}
    share = pl.col("educ_group").replace_strict(shares, return_dtype=pl.Float64)
    # Null for a cell without a unit, so the sums below skip it.
    units = pl.col("unit") * pl.col("hours_total")
    no_unit_hours = pl.col("hours_total").filter(pl.col("unit").is_null())
    return (
        _with_units(rows, wage_column, efficiency, wage_years)
        .group_by("income_year")
        .agg(
            ln_supply=((share * units).sum() / ((1 - share) * units).sum()).log(),
            hours_share_no_wage=no_unit_hours.sum() / pl.col("hours_total").sum(),
        )
        .sort("income_year")
    )
